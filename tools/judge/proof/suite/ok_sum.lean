-- statement: Toy.sum_upto
-- expect: accepted
import Toy.Statements

theorem _root_.Toy.sum_upto.solution (n : Nat) : 2 * (List.range (n + 1)).sum = n * (n + 1) := by
  induction n with
  | zero => rfl
  | succ k ih =>
    rw [List.range_succ, List.sum_append, List.sum_cons, List.sum_nil, Nat.mul_add, ih]
    simp only [Nat.mul_add, Nat.add_mul, Nat.mul_one, Nat.one_mul, Nat.add_zero]
    omega
