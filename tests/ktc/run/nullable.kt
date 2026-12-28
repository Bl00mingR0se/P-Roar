// String? through every path: declarations, parameters, results, when, ?:, +
fun show(s: String?) { println(s) }
fun same(s: String?): String? = s
fun orDash(s: String?) = s ?: "-"
fun maybe(n: Int): String? = if (n > 0) "n=$n" else null
fun pick(n: Int): String? {
    return when (n) {
        0 -> null
        1 -> "one"
        else -> "many"
    }
}
fun chain(a: String?, b: String?, c: String): String = a ?: b ?: c

fun main() {
    var x: String? = "a"
    println(x ?: "none")
    x = null
    println(x ?: "none")
    println(x)
    println("v=$x")
    println("" + x)
    println(x + "tail")
    println(x + 1)
    x = "again"
    println(x)
    show(null)
    show("s")
    println(same(null))
    println(same("k"))
    println(orDash(null) + orDash("q"))
    println(maybe(3))
    println(maybe(0))
    println(pick(0))
    println(pick(1))
    println(pick(5))
    println(chain(null, null, "c"))
    println(chain(null, "b", "c"))
    println(chain("a", "b", "c"))
    println(maybe(0) == null)
    println(maybe(2) != null)
    println(maybe(2) == "n=2")
    println(null)
    println("done")
}
