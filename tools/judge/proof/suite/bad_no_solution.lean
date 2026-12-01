-- statement: Toy.add_comm'
-- expect: refused
-- reason: holds no theorem
-- alone: holds no theorem
import Toy.Statements

theorem other : ∀ a b : Nat, a + b = b + a := by
  intro a b
  omega
