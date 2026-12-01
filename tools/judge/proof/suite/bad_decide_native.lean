-- statement: Toy.double
-- expect: refused
-- reason: native
import Toy.Statements

theorem helper : 2 + 2 = 2 * 2 := by decide +native

theorem _root_.Toy.double.solution (n : Nat) : n + n = 2 * n := by omega
