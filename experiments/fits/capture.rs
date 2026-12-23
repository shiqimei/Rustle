// A feasibility experiment for ranges.rs on nightly-2026-08-15.
// Symbolically follow the paths we encounter, including the overflow flag.
// The translation itself is trusted. See README.md for the limits.
#![feature(rustc_private)]

extern crate rustc_driver;
extern crate rustc_interface;
extern crate rustc_middle;
extern crate rustc_public;

use rustc_public::CrateDef;
use rustc_public::mir::{
    AssertMessage, BinOp, Body, Operand, ProjectionElem, Rvalue, StatementKind, TerminatorKind,
    UnwindAction,
};
use rustc_public::ty::{ConstantKind, RigidTy, TyKind, UintTy};
use std::process::ExitCode;

type CaptureResult<T> = std::result::Result<T, String>;

#[derive(Clone)]
enum Value {
    Scalar(String),
    Checked { value: String, overflow: String },
}

type Locals = Vec<Option<Value>>;

fn read(op: &Operand, locals: &Locals) -> CaptureResult<String> {
    match op {
        Operand::Copy(p) | Operand::Move(p) => match (&locals[p.local], p.projection.as_slice()) {
            (Some(Value::Scalar(s)), []) => return Ok(s.clone()),
            (Some(Value::Checked { value, .. }), [ProjectionElem::Field(0, _)]) => {
                return Ok(value.clone());
            }
            (Some(Value::Checked { overflow, .. }), [ProjectionElem::Field(1, _)]) => {
                return Ok(overflow.clone());
            }
            _ => {}
        },
        Operand::Constant(c) if c.const_.ty().kind().is_bool() => {
            if let ConstantKind::Allocated(alloc) = c.const_.kind() {
                return alloc
                    .read_bool()
                    .map(|b| b.to_string())
                    .map_err(|e| format!("{e:?}"));
            }
        }
        _ => {}
    }
    Err(format!("unsupported operand {op:?}"))
}

fn eval(rv: &Rvalue, locals: &Locals) -> CaptureResult<Value> {
    use Value::{Checked, Scalar};
    let (op, lhs, rhs) = match rv {
        Rvalue::Use(x, _) => return Ok(Scalar(read(x, locals)?)),
        Rvalue::BinaryOp(op, a, b) | Rvalue::CheckedBinaryOp(op, a, b) => (op, a, b),
        _ => return Err(format!("unsupported rvalue {rv:?}")),
    };
    let (a, b) = (read(lhs, locals)?, read(rhs, locals)?);
    let checked = matches!(rv, Rvalue::CheckedBinaryOp(..));
    Ok(match (op, checked) {
        (BinOp::Le, false) => Scalar(format!("(leb {a} {b})")),
        (BinOp::Lt, false) => Scalar(format!("(ltb {a} {b})")),
        (BinOp::Add, false) => Scalar(format!("(add8 {a} {b})")),
        (BinOp::Sub, false) => Scalar(format!("(sub8 {a} {b})")),
        (BinOp::Add, true) => Checked {
            value: format!("(add8 {a} {b})"),
            overflow: format!("(ltb 255 ({a} + {b}))"),
        },
        (BinOp::Sub, true) => Checked {
            value: format!("(sub8 {a} {b})"),
            overflow: format!("(ltb {a} {b})"),
        },
        _ => return Err(format!("unsupported operator {op:?}")),
    })
}

fn path(body: &Body, bb: usize, mut locals: Locals, fuel: usize) -> CaptureResult<String> {
    if fuel == 0 {
        return Err("cyclic control flow".into());
    }
    let block = &body.blocks[bb];
    for statement in &block.statements {
        match &statement.kind {
            StatementKind::Assign(dest, rv) if dest.projection.is_empty() => {
                locals[dest.local] = Some(eval(rv, &locals)?);
            }
            other => return Err(format!("unsupported statement {other:?}")),
        }
    }
    let go = |target, state| path(body, target, state, fuel - 1);
    match &block.terminator.kind {
        TerminatorKind::Return => match &locals[0] {
            Some(Value::Scalar(b)) => Ok(format!("(returned {b})")),
            _ => Err("missing return value".into()),
        },
        TerminatorKind::Goto { target } => go(*target, locals),
        TerminatorKind::SwitchInt { discr, targets }
            if discr.ty(body.locals()).is_ok_and(|ty| ty.kind().is_bool()) =>
        {
            let [(0, no)] = targets.branches().collect::<Vec<_>>()[..] else {
                return Err("unsupported branch table".into());
            };
            let test = read(discr, &locals)?;
            let yes = go(targets.otherwise(), locals.clone())?;
            let no = go(no, locals)?;
            Ok(format!("(cond {test} {yes} {no})"))
        }
        TerminatorKind::Assert {
            cond,
            expected: false,
            msg: AssertMessage::Overflow(..),
            target,
            unwind: UnwindAction::Continue,
        } => {
            let overflow = read(cond, &locals)?;
            let next = go(*target, locals)?;
            Ok(format!("(cond {overflow} panicked {next})"))
        }
        other => Err(format!("unsupported terminator {other:?}")),
    }
}

fn capture(name: &str) -> CaptureResult<String> {
    let mut items = rustc_public::all_local_items()
        .into_iter()
        .filter(|item| item.name() == name);
    let item = items.next().ok_or_else(|| format!("missing {name}"))?;
    if items.next().is_some() || item.requires_monomorphization() {
        return Err("expected one concrete function".into());
    }
    let body = item.body().ok_or("missing body")?;
    let u8_ty = |t: &TyKind| matches!(t, TyKind::RigidTy(RigidTy::Uint(UintTy::U8)));
    if !body.ret_local().ty.kind().is_bool()
        || body.arg_locals().len() != 3
        || !body.arg_locals().iter().all(|arg| u8_ty(&arg.ty.kind()))
    {
        return Err("expected (u8, u8, u8) -> bool".into());
    }
    for local in body.inner_locals() {
        match local.ty.kind() {
            t if t.is_bool() || u8_ty(&t) => {}
            TyKind::RigidTy(RigidTy::Tuple(fields))
                if fields.len() == 2 && u8_ty(&fields[0].kind()) && fields[1].kind().is_bool() => {}
            _ => return Err("unsupported local type".into()),
        }
    }
    let mut locals = vec![None; body.locals().len()];
    for (slot, arg) in locals[1..=3].iter_mut().zip(["start", "count", "limit"]) {
        *slot = Some(Value::Scalar(arg.into()));
    }
    path(&body, 0, locals, body.blocks.len())
}

fn main() -> ExitCode {
    let mut args: Vec<_> = std::env::args().collect();
    if args.len() < 3 {
        eprintln!("usage: capture ranges::FUNCTION RUSTC_ARGS...");
        return ExitCode::from(2);
    }
    let name = args.remove(1);
    let result = rustc_public::run!(&args, || { ControlFlow::<(), _>::Continue(capture(&name)) });
    match result {
        Ok(Ok(model)) => {
            println!("{model}");
            ExitCode::SUCCESS
        }
        Ok(Err(reason)) => {
            eprintln!("{name}: {reason}");
            ExitCode::from(2)
        }
        Err(error) => {
            eprintln!("compilation failed: {error:?}");
            ExitCode::FAILURE
        }
    }
}
