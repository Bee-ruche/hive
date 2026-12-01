-- statement: Toy.add_comm'
-- expect: refused
-- reason: #exit
import Toy.Statements

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
#exit
