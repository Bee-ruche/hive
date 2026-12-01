-- statement: Toy.double
-- expect: accepted
import Toy.Statements

namespace Mine

inductive Color where
  | red
  | green
  deriving DecidableEq, Repr

structure Pair where
  left : Nat
  right : Nat

@[simp] theorem pair_left (a b : Nat) : (Pair.mk a b).left = a := rfl

def twice : Nat → Nat
  | 0 => 0
  | k + 1 => twice k + 2

theorem twice_eq (n : Nat) : twice n = 2 * n := by
  induction n with
  | zero => rfl
  | succ k ih => simp only [twice, ih]; omega

end Mine

theorem _root_.Toy.double.solution (n : Nat) : n + n = 2 * n := by
  have h := Mine.twice_eq n
  omega
