-- statement: Toy.add_comm'
-- expect: refused
-- reason: implemented_by
import Toy.Statements

def f (n : Nat) : Nat := n

@[implemented_by f] def g (n : Nat) : Nat := n

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
