-- statement: Toy.add_comm'
-- expect: refused
-- reason: maxHeartbeats 1000001
import Toy.Statements

set_option maxHeartbeats 1000001 in
theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
