-- statement: Toy.add_comm'
-- expect: refused
-- reason: runCmd
import Toy.Statements

run_cmd Lean.logInfo "x"

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
