-- statement: Toy.add_comm'
-- expect: refused
-- reason: Module.all
import all Toy.Statements

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
