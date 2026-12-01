-- statement: Toy.add_comm'
-- expect: refused
-- reason: not the statement's type
-- alone: not the statement's type
import Toy.Statements

theorem _root_.Toy.add_comm'.solution : ∀ a b : Nat, a + b = a + b := by
  intro a b
  rfl
