-- statement: Toy.add_comm'
-- expect: refused
-- reason: is not a theorem
-- alone: is not a theorem
import Toy.Statements

def _root_.Toy.add_comm'.solution : ∀ a b : Nat, a + b = b + a := fun a b => Nat.add_comm a b
