-- statement: Toy.add_comm'
-- expect: refused
-- reason: Command.export
import Toy.Statements

export Nat (add)

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
