-- statement: Toy.add_comm'
-- expect: refused
-- reason: Command.notation
import Toy.Statements

notation "⊕⊕" => Nat.add

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
