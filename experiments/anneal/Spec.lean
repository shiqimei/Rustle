module
prelude
public import Trusted.MirSemantics

@[expose] public section

namespace Spec

open Trusted.MirAst Trusted.MirSemantics

def byte (n : Nat) : Val := .scalar ⟨.i8, false, BitVec.ofNat 128 n⟩

def answer (start count limit : Nat) : Val :=
  .bool (decide (start + count ≤ limit))

noncomputable def fits (program : Program) : Prop :=
  ∀ start count limit : Nat, start < 256 → count < 256 → limit < 256 →
    let entry := entryProgForBody program 0
    let call : Query := { args := [byte start, byte count, byte limit] }
    let result := TerminalOut.returned ⟨answer start count limit, ⟨[]⟩⟩
    SatisfiesPost entry call (fun out => out = result) ∧
      (¬ Diverges entry call) ∧ Behavior entry call result

noncomputable def specs : Specs := ⟨fun _ _ => True, fits⟩

end Spec

end
