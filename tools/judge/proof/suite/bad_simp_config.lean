-- statement: Toy.add_comm'
-- expect: refused
-- reason: valConfigItem
import Toy.Statements

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  simp (config := { maxSteps := 100 }) only [Nat.add_comm]
