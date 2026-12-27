fun mix(a: Int, b: Long, c: Boolean, d: String): String = "$a,$b,$c,$d"
fun sq(x: Int) = x * x
fun wide(x: Long) = x * x
fun noisy(tag: String, v: Int): Int {
    print(tag)
    print(" ")
    return v
}
private fun hidden(x: Int): Int = -x
internal fun shared(s: String): Int = s.length
fun main() {
    println(mix(1, 2L, true, "z"))
    println(mix(-1, -9223372036854775807L - 1, false, ""))
    println(sq(46341))
    println(wide(3000000000))
    println(2147483647 + 1)
    println(9223372036854775807L + 1L)
    val m = -2147483648
    println(m - 1)
    println(m / -1)
    println(m % -1)
    println(7 / -2)
    println(-7 / 2)
    println(-7 % 2)
    println(7 % -2)
    println(1 shl 35)
    println(1L shl 35)
    println(-16 shr 2)
    println(-16 ushr 28)
    println(-16L ushr 60)
    println(6 and 3)
    println(6 or 9)
    println(6 xor 5)
    println(5.inv())
    println(5L.inv())
    println(0xFF)
    println(0xFFFF_FFFF)
    println(0b1010_1010)
    println(1_000_000)
    println(100.toLong() * 100000000)
    println(5000000000.toInt())
    println(12345.toString() + 1)
    println("len=${"héllo ✓".length} é ✓ \u0041 \t| \$x \\ \"q\"")
    println(hidden(5) + shared("abcd"))
    var s = "a"
    s += 1
    s += true
    s += 9L
    s = s + "!" + 2 + 3
    println(s)
    var n = 10
    n += 5
    n -= 2
    n *= 3
    n /= 2
    n %= 7
    n++
    n--
    ++n
    println(n)
    var w = 10L
    w += 5
    w *= 1000000000
    w--
    println(w)
    println(1 + 2 * 3 - 4 / 2)
    println((1 + 2) * (3 - 4))
    println(-(-5))
    println(+5 - -3)
    println("" + (1 < 2) + (2L >= 3) + (3 == 3) + (4L != 4L))
    println("ab" == "a" + "b")
    println("ab" != "ab")
    println("apple" < "banana")
    println("b" >= "c")
    println(!(1 > 0) || 2 > 1 && !false)
    println(true and false)
    println(true or false)
    println(true xor true)
    println(1 < 2L)
    println(noisy("x", 1) in noisy("a", 0)..noisy("b", 2))
    println(noisy("x", 1) in noisy("a", 0) until noisy("b", 1))
    println(noisy("x", 1) !in noisy("a", 2) downTo noisy("b", 0))
    println(5L in 1L..9L)
    val big: Long = 5
    println(big + 1)
    val neg: Long = -5
    println(neg)
    val pick: Long = if (big > 0) 1 else 2
    println(pick + 9223372036854775807L)
    println(noisy("p", 3) + noisy("q", 4) * noisy("r", 5))
    println("${noisy("t", 1)}-${noisy("u", 2)}")
}
