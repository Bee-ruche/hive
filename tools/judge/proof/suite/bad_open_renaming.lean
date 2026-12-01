-- statement: Toy.add_comm'
-- expect: refused
-- reason: openRenaming
import Toy.Statements

open Nat renaming add → plus

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
