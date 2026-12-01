-- statement: Toy.double
-- expect: refused
-- reason: Grind.grindSeq
import Toy.Statements

theorem _root_.Toy.double.solution (n : Nat) : n + n = 2 * n := by grind => ring
