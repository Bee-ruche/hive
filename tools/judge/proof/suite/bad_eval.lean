-- statement: Toy.add_comm'
-- expect: refused
-- reason: Command.eval
import Toy.Statements

#eval IO.println "hello"

theorem _root_.Toy.add_comm'.solution : type_of% @Toy.add_comm' := by
  intro a b
  omega
