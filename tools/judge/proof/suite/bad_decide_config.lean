-- statement: Toy.double
-- expect: refused
-- reason: valConfigItem
import Toy.Statements

theorem helper : 2 + 2 = 2 * 2 := by decide (config := { native := true })

theorem _root_.Toy.double.solution (n : Nat) : n + n = 2 * n := by omega
