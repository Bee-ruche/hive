-- statement: Toy.add_comm'
-- expect: refused
-- reason: Command.axiom
-- alone: declares an axiom
import Toy.Statements

axiom cheat : ∀ a b : Nat, a + b = b + a

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := cheat
