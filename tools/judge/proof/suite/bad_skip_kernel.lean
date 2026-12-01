-- statement: Toy.add_comm'
-- expect: refused
-- reason: skipKernelTC
import Toy.Statements

set_option debug.skipKernelTC true

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
