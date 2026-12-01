-- statement: Toy.add_comm'
-- expect: refused
-- reason: maxHeartbeats 0
import Toy.Statements

set_option maxHeartbeats 0 in
theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
