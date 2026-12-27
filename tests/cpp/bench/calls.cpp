extern "C" int putchar(int);
void digits(unsigned long v) {
    if (v >= 10) digits(v / 10);
    putchar('0' + static_cast<int>(v % 10));
}
void show(unsigned long v) { digits(v); putchar('\n'); }
// recursive calls and int arithmetic
int fib(int n) { return n < 2 ? n : fib(n - 1) + fib(n - 2); }
int main() {
    show(fib(35));
    return 0;
}
