-- statement: Toy.add_comm'
-- expect: refused
-- reason: Command.unsafe
-- alone: ACCEPTED
import Toy.Statements

unsafe def u : Nat := 0

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
