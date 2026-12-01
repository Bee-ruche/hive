-- statement: Toy.add_comm'
-- expect: accepted
import Toy.Statements

set_option maxHeartbeats 400000 in
theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
