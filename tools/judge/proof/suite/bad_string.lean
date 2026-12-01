-- statement: Toy.add_comm'
-- expect: refused
-- reason: kind str
import Toy.Statements

def s : String := "text"

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
