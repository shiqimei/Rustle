module
prelude
public import Expected
import Anneal.MirSymExec.SymTree
import Anneal.InitLemmas

namespace Proof

open Trusted.MirAst Trusted.MirSemantics Anneal.MirWp Anneal.MirTotal
open Anneal.MirSymExec Anneal.MirSymExecCall Anneal.MirSymExec.SymTree

private def x : SymScalar := .var 0 .i8 false
private def y : SymScalar := .var 1 .i8 false
private def z : SymScalar := .var 2 .i8 false
private def args : List SymVal := [.scalar x, .scalar y, .scalar z]
private def tree : SymPathTree :=
  .splitBool (.cmp .le x z) (.ret (.conc (.bool false)) [])
    (.ret (.bool (.cmp .le y (.binOp .sub z x))) [])

-- Check both arms against the actual capture before reasoning about their values.
private theorem treeEval :
    symProgExecTree (entryProgForBody Captured.program 0) [] 32
      (symProgEntry 0 Captured.body_0 args) = some tree := rfl

private def scalar (a : Nat) : ScalarVal := ⟨.i8, false, BitVec.ofNat 128 a⟩

private theorem widen {a : Nat} (ha : a < 256) :
    (BitVec.ofNat 128 a).toNat = a :=
  Nat.mod_eq_of_lt (Nat.lt_trans ha (by decide))

private theorem bound {a : Nat} (ha : a < 256) :
    (BitVec.ofNat 128 a).toNat < intWidthModulus .i8 := by
  rw [widen ha]
  exact ha

private theorem decideIff {p q : Prop} [Decidable p] [Decidable q]
    (h : p ↔ q) : decide p = decide q := by
  cases (inferInstance : Decidable p) with
  | isTrue hp => rw [decide_eq_true hp, decide_eq_true (h.mp hp)]
  | isFalse hp => rw [decide_eq_false hp, decide_eq_false (fun hq => hp (h.mpr hq))]

private theorem compareBytes {env : SymEnv} {u v : SymScalar} {a b : Nat}
    (hu : u.eval env = scalar a) (hv : v.eval env = scalar b)
    (ha : a < 256) (hb : b < 256) :
    (SymBool.cmp .le u v).eval env = decide (a ≤ b) := by
  dsimp only [SymBool.eval]
  rw [hu, hv, evalBinOpComp_eq]
  change decide (decodeScalar (scalar a) ≤ decodeScalar (scalar b)) = _
  unfold scalar
  rw [decodeScalar_unsigned_of_lt (bound ha), decodeScalar_unsigned_of_lt (bound hb),
    widen ha, widen hb]
  exact decideIff (Anneal.InitLemmas.int_ofNat_le_iff a b)

private theorem subtractBytes {env : SymEnv} {u v : SymScalar} {a b : Nat}
    (hu : u.eval env = scalar a) (hv : v.eval env = scalar b)
    (ha : a < 256) (hb : b < 256) (hle : b ≤ a) :
    (SymScalar.binOp .sub u v).eval env = scalar (a - b) := by
  dsimp only [SymScalar.eval]
  rw [hu, hv, evalBinOpComp_eq, scalar, scalar,
    evalBinOp_sub_unsigned_eq .i8 (bound ha) (bound hb), widen ha, widen hb]
  have shift : a + (256 - b) = a - b + 256 := by
    calc
      _ = (a - b + b) + (256 - b) := by rw [Nat.sub_add_cancel hle]
      _ = _ := by rw [Nat.add_assoc, Nat.add_sub_of_le (Nat.le_of_lt hb)]
  have small : a - b < 256 := Nat.lt_of_le_of_lt (Nat.sub_le _ _) ha
  change scalar ((a + (256 - b)) % 256) = _
  rw [shift, Nat.add_mod_right, Nat.mod_eq_of_lt small]

private def inputs (a b c : Nat) : SymEnv
  | 0 => Spec.byte a
  | 1 => Spec.byte b
  | _ => Spec.byte c

private theorem branches (a b c : Nat) (ha : a < 256) (hb : b < 256) (hc : c < 256)
    (hx : x.eval (inputs a b c) = scalar a)
    (hy : y.eval (inputs a b c) = scalar b)
    (hz : z.eval (inputs a b c) = scalar c) :
    SymTreeHolds (entryProgForBody Captured.program 0) (inputs a b c)
      (fun v => v = Spec.answer a b c) tree := by
  have guard := compareBytes hx hz ha hc
  refine ⟨fun h => ⟨rfl, ?_⟩, fun h => ⟨rfl, ?_⟩⟩
  · have hnot : ¬ a ≤ c := of_decide_eq_false (guard.symm.trans h)
    have hsum : ¬ a + b ≤ c := fun hs => hnot (Nat.le_trans (Nat.le_add_right _ _) hs)
    change Val.bool false = Spec.answer a b c
    rw [Spec.answer, decide_eq_false hsum]
  · have hle : a ≤ c := of_decide_eq_true (guard.symm.trans h)
    have hd := subtractBytes hz hx hc ha hle
    have hcmp := compareBytes hy hd hb (Nat.lt_of_le_of_lt (Nat.sub_le _ _) hc)
    change Val.bool ((SymBool.cmp .le y (.binOp .sub z x)).eval (inputs a b c)) = _
    rw [hcmp, Spec.answer, Nat.add_comm a b]
    exact congrArg Val.bool (decideIff ⟨Nat.add_le_of_le_sub hle, Nat.le_sub_of_add_le⟩)

private theorem isByte {n : Nat} (hn : n < 256) :
    checkVal (Spec.byte n) (.int .i8 false) = true :=
  checkVal_int_iff.mpr ⟨_, rfl, truncateBits_of_toNat_lt (bound hn)⟩

private theorem total : Spec.fits Captured.program := by
  intro a b c ha hb hc
  have hx : x.eval (inputs a b c) = scalar a := by
    change (⟨.i8, false, truncateBitsComp .i8 (BitVec.ofNat 128 a)⟩ : ScalarVal) = _
    rw [truncateBitsComp_eq, truncateBits_of_toNat_lt (bound ha)]
    rfl
  have hy : y.eval (inputs a b c) = scalar b := by
    change (⟨.i8, false, truncateBitsComp .i8 (BitVec.ofNat 128 b)⟩ : ScalarVal) = _
    rw [truncateBitsComp_eq, truncateBits_of_toNat_lt (bound hb)]
    rfl
  have hz : z.eval (inputs a b c) = scalar c := by
    change (⟨.i8, false, truncateBitsComp .i8 (BitVec.ofNat 128 c)⟩ : ScalarVal) = _
    rw [truncateBitsComp_eq, truncateBits_of_toNat_lt (bound hc)]
    rfl
  have hargs : args.map (SymVal.eval (inputs a b c)) =
      [Spec.byte a, Spec.byte b, Spec.byte c] := by
    dsimp only [args, List.map, SymVal.eval]
    rw [hx, hy, hz]
    rfl
  have valid : ValidEntryArgs Captured.body_0 (args.map (SymVal.eval (inputs a b c))) := by
    rw [hargs]
    change checkArgsMatch _ [.int .i8 false, .int .i8 false, .int .i8 false] = true
    exact checkArgsMatch_cons_iff.mpr ⟨_, _, rfl, isByte ha,
      checkArgsMatch_cons_iff.mpr ⟨_, _, rfl, isByte hb,
        checkArgsMatch_cons_iff.mpr ⟨_, _, rfl, isByte hc, rfl⟩⟩⟩
  have all := symProgExecTree_entry_eq_behavior rfl rfl (inputs a b c) valid
    treeEval (branches a b c ha hb hc hx hy hz)
  rw [hargs] at all
  exact ⟨all.2.2.2 _ rfl, all.2.2.1, all.2.1⟩

-- Relate Anneal's entire valid argument domain to the naturals in the contract.
private theorem decodeByte {v : Val} (h : checkVal v (.int .i8 false) = true) :
    ∃ n : Nat, n < 256 ∧ v = Spec.byte n := by
  let ⟨bits, hv, ht⟩ := checkVal_int_iff.mp h
  subst v
  have small : bits.toNat < 256 := by
    rw [← ht, toNat_truncateBits]
    exact Nat.mod_lt _ (by decide)
  refine ⟨bits.toNat, small, ?_⟩
  have hbits : BitVec.ofNat 128 bits.toNat = bits := bitVec_eq_of_toNat_eq (widen small)
  rw [Spec.byte, hbits]

public theorem verify : Expected.claim := by
  refine ⟨rfl, rfl, rfl, rfl, rfl, rfl, ?_, total⟩
  intro id body found
  cases id with
  | succ _ => cases found
  | zero =>
    have same : Captured.program.bodies[0] = body := Option.some.inj found
    subst body
    refine ⟨found, rfl, ?_⟩
    intro vs valid _
    change checkArgsMatch vs [.int .i8 false, .int .i8 false, .int .i8 false] = true at valid
    let ⟨v₁, rs₁, e₁, va, rest⟩ := checkArgsMatch_cons_iff.mp valid
    let ⟨v₂, rs₂, e₂, vb, rest⟩ := checkArgsMatch_cons_iff.mp rest
    let ⟨v₃, rs₃, e₃, vc, done⟩ := checkArgsMatch_cons_iff.mp rest
    rw [e₁, e₂, e₃, checkArgsMatch_nil_iff.mp done]
    let ⟨a, ha, ea⟩ := decodeByte va
    let ⟨b, hb, eb⟩ := decodeByte vb
    let ⟨c, hc, ec⟩ := decodeByte vc
    rw [ea, eb, ec]
    exact (total a b c ha hb hc).1.1

end Proof
