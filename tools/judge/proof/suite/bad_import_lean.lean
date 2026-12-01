-- statement: Toy.add_comm'
-- expect: refused
-- reason: import of Lean
import Toy.Statements
import Lean

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
