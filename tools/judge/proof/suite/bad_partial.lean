-- statement: Toy.add_comm'
-- expect: refused
-- reason: Command.partial
import Toy.Statements

partial def loop (n : Nat) : Nat := loop n

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
