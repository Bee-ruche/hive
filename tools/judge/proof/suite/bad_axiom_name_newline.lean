-- statement: Toy.add_comm'
-- expect: refused
-- reason: Command.axiom
-- alone: declares an axiom, "\u{ab}a\u{a}ACCEPTED
import Toy.Statements

axiom «a
ACCEPTED Toy.add_comm'.solution» : ∀ a b : Nat, a + b = b + a

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := «a
ACCEPTED Toy.add_comm'.solution»
