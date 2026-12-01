-- statement: Toy.add_comm'
-- expect: refused
-- reason: Command.private
import Toy.Statements

private theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
