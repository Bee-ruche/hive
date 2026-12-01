-- statement: Toy.add_comm'
-- expect: refused
-- reason: exact?
import Toy.Statements

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  exact?
