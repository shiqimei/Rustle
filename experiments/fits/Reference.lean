import Std

def fits (start count limit : BitVec 8) : Bool :=
  decide (start ≤ limit) && decide (count ≤ limit - start)

theorem sub_safe (start limit : BitVec 8) (guard : start ≤ limit) :
    (limit - start).toNat + start.toNat = limit.toNat := by
  rw [BitVec.toNat_sub_of_le guard]
  rw [BitVec.le_def] at guard
  omega

theorem fits_correct (start count limit : BitVec 8) :
    fits start count limit = decide (start.toNat + count.toNat ≤ limit.toNat) := by
  apply Bool.eq_iff_iff.mpr
  simp only [fits, Bool.and_eq_true, decide_eq_true_eq]
  by_cases guard : start ≤ limit
  · have h := sub_safe start limit guard
    simp only [BitVec.le_def] at guard ⊢
    omega
  · simp only [BitVec.le_def] at guard ⊢
    omega

#print axioms fits_correct
#print axioms sub_safe
