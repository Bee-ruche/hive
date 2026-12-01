-- statement: Toy.double
-- expect: refused
-- reason: ofReduceBool
import Toy.Statements

theorem helper : (true = true) := Lean.ofReduceBool true true rfl

theorem _root_.Toy.double.solution (n : Nat) : n + n = 2 * n := by omega
