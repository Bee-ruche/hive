-- statement: Toy.double
-- expect: refused
-- reason: valConfigItem
import Toy.Statements

theorem helper : 2 + 2 = 2 * 2 := by decide (kernel := true)
