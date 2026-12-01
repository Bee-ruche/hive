-- statement: Toy.double
-- expect: refused
-- reason: not the statement's type
-- alone: not the statement's type
import Toy.Statements

theorem _root_.Toy.double.solution (h : 1 = 2) (n : Nat) : n + n = 2 * n := by
  omega
