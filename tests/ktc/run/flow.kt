fun grade(n: Int): String = when {
    n >= 90 -> "A"
    n >= 80 -> "B"
    else -> "C"
}
fun kind(n: Int): String {
    return when (n) {
        0 -> "zero"
        1, 2, 3 -> "small"
        in 4..10 -> "medium"
        !in -100..100 -> "huge"
        else -> "other"
    }
}
fun word(s: String) = when (s) {
    "a", "b" -> 1
    "c" + "d" -> 2
    else -> 3
}
fun collatz(start: Long): Int {
    var x = start
    var steps = 0
    while (x != 1L) {
        x = if (x % 2 == 0L) x / 2 else 3 * x + 1
        steps++
    }
    return steps
}
fun gcd(a: Int, b: Int): Int = if (b == 0) a else gcd(b, a % b)
fun isEven(n: Int): Boolean = if (n == 0) true else isOdd(n - 1)
fun isOdd(n: Int): Boolean = if (n == 0) false else isEven(n - 1)
fun firstDivisor(n: Int): Int {
    var i = 2
    while (true) {
        if (n % i == 0) return i
        i++
    }
}
fun early(n: Int) {
    if (n > 0) {
        println("pos")
        return
    }
    println("nonpos")
}
fun dead(n: Int): Int {
    while (true) {
        return n
    }
}
fun nothingBranches(n: Int): Int {
    if (n > 0) {
        return 1
    } else {
        return 2
    }
}
fun main() {
    for (i in listOfGrades()..listOfGrades() + 2) println(grade(i * 10 + 60))
    for (n in -101..-99) println(kind(n))
    for (n in 0 until 12) print(kind(n) + " ")
    println()
    println(word("a") + word("b") * 10 + word("cd") * 100 + word("zz") * 1000)
    println(collatz(27L))
    println(gcd(1071, 462))
    println(isEven(100))
    println(firstDivisor(91))
    early(1)
    early(-1)
    println(dead(7))
    println(nothingBranches(5) + nothingBranches(-5))
    var total = 0
    for (i in 0..100) {
        if (i % 3 == 0) continue
        if (i > 50) break
        total += i
    }
    println(total)
    for (i in 10 downTo 7) print(i)
    println()
    for (i in 2147483645..2147483647) print("$i ")
    println()
    for (i in -2147483646 downTo -2147483648) print("$i ")
    println()
    for (i in 9223372036854775806L..9223372036854775807L) print("$i ")
    println()
    for (i in 2147483645 until 2147483647) print("$i ")
    println()
    for (i in 5..4) print("never")
    for (i in 0 until 0) print("never")
    for (i in 0 downTo 1) print("never")
    val lim = 3L
    for (i in 0..lim) print(i + 2147483647)
    println()
    var k = 0
    do {
        val j = k * k
        k++
    } while (j < 20)
    println(k)
    var d = 0
    do {
        d++
        if (d < 3) continue
    } while (d < 5)
    println(d)
    var outer = 0
    for (a in 1..5) {
        var b = 0
        while (b < a) {
            b++
            if (b == 2) continue
            if (b == 4) break
            outer += b
        }
    }
    println(outer)
    var acc = 0
    for (i in 1..10) {
        acc = acc + 100 * (if (i > 5) break else i)
    }
    println(acc)
    println(1 + (if (acc > 0) { val t = acc / 2; t * 3 } else 0))
    println(maxOfThree(3, 9, 4))
    val flag = acc > 10 && (acc < 100000 || acc % 2 == 0)
    println(flag)
    println("sum: ${if (flag) "yes" else "no"} ${when (acc % 3) { 0 -> "a"; 1 -> "b"; else -> "c" }}")
    when (acc) {
        1500 -> println("fifteen hundred")
        else -> println("not")
    }
    if (acc > 0) println("done") else if (acc == 0) println("zero") else println("neg")
}
fun listOfGrades() = 0
fun maxOfThree(a: Int, b: Int, c: Int): Int {
    var m = a
    if (b > m) m = b
    if (c > m) {
        m = c
    }
    return m
}
