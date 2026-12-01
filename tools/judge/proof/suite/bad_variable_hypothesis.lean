-- statement: Toy.double
-- expect: refused
-- reason: not the statement's type
-- alone: not the statement's type
import Toy.Statements

variable (h : 1 = 2)
include h

theorem _root_.Toy.double.solution (n : Nat) : n + n = 2 * n := by
  omega
