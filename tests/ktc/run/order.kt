// which parts of "x in lo..hi" run, and in what order, is what kotlinc's build
// does: the upper bound is skipped only when x and lo are variables or constants
fun f(t: String, v: Int): Int {
    print(t)
    return v
}
fun g(t: String, v: Long): Long {
    print(t)
    return v
}
fun main() {
    val v = 1
    val n = 3
    var i = 0
    while (i < 7) {
        println(f("L", 2) in f("a", 3)..f("b", 5))
        println(i in f("a", 3)..f("b", 5))
        println(i in 3..f("b", 5))
        println(i in n..f("b", 5))
        println(i in f("a", 3)..5)
        println(i !in 3 until f("b", 5))
        println(i in n until f("b", 5))
        println(i + 0 in 3..f("b", 5))
        println(3 in i..f("b", 5))
        println(f("x", i) in 3..f("b", 5))
        println((if (i > 0) i else 0) in 3..f("b", 5))
        println(i in f("a", 3) downTo f("b", 1))
        println(i !in 5 downTo f("b", 1))
        println(f("x", i) in f("a", 5) downTo n)
        when (i) {
            in 3..f("b", 5) -> println(" low")
            !in f("c", 0)..f("d", 9) -> println(" out")
            in f("e", 9) downTo f("g", 6) -> println(" down")
            else -> println(" else")
        }
        when (f("s", i)) {
            in n until f("h", 6) -> println(" mid")
            else -> println(" other")
        }
        i++
    }
    // constants kotlinc folds, and look-alikes it does not
    println(1 in 3..f("h", 20))
    println((1 + 0) in 3..f("h", 20))
    println((6 / 2 - 2) in 3..f("h", 20))
    println((1 and 3) in 3..f("h", 20))
    println(7 / (0 or 1) - 6 in 3..f("h", 20))
    println((-2147483647 - 1) / (-1 or 0) - 2147483647 in 3..f("h", 20))
    println(7L % (2L or 0L) in 3L..g("h", 20L))
    println(-(-1) in 3..f("h", 20))
    println("abc".length - 2 in 3..f("h", 20))
    println("a${1}b".length - 2 in 3..f("h", 20))
    println(3.toString().length in 3..f("h", 20))
    println(("a" + 1).length in 3..f("h", 20))
    println(3L.toInt() - 2 in 3..f("h", 20))
    println((if (true) 1 else 2) + 0 in 3..f("h", 20))
    println((when { true -> 1; else -> 2 }) + 0 in 3..f("h", 20))
    println((if (1 > 0) 1 else 2).toString().length in 3..f("h", 20))
    println((if (true) 1 else v) + 0 in 3..f("h", 20))
    println((if (v > 0) 1 else 1) + 0 in 3..f("h", 20))
    println((when (1) { 1 -> 1; else -> 2 }) + 0 in 3..f("h", 20))
    println((if (true) 1 else 2) in 3..f("h", 20))
    println(v + 0 in 3..f("h", 20))
    println(-v in 3..f("h", 20))
    println(v.inv() in 3..f("h", 20))
    println("$v".length in 3..f("h", 20))
    println(1L in 3L..g("h", 20L))
    println(1L in 3L until g("h", 20L))
    println(v in (3 shl 1)..f("h", 20))
    println(v in (v + 2)..f("h", 20))
    println(y())
}
fun y(): Int {
    val y = 1
    - 1
    return y
}
