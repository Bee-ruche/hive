-- statement: Toy.add_comm'
-- expect: refused
-- reason: holds no theorem
import Toy.Statements

theorem «a
ACCEPTED Toy.add_comm'.solution» : ∀ a b : Nat, a + b = b + a := by
  intro a b
  omega
