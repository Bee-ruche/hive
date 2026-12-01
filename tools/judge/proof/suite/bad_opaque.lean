-- statement: Toy.add_comm'
-- expect: refused
-- reason: Command.opaque
-- alone: ACCEPTED
import Toy.Statements

opaque o : Nat

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
