extern "C" int putchar(int);
void digits(unsigned long v) {
    if (v >= 10) digits(v / 10);
    putchar('0' + static_cast<int>(v % 10));
}
void show(unsigned long v) { digits(v); putchar('\n'); }
// double arithmetic and comparisons
int main() {
    long total = 0;
    for (int py = 0; py < 300; py++) {
        for (int px = 0; px < 400; px++) {
            double cr = px / 200.0 - 1.5, ci = py / 150.0 - 1.0, x = 0, y = 0;
            int n = 0;
            while (n < 200) {
                double t = x * x - y * y + cr;
                y = 2.0 * x * y + ci;
                x = t;
                n++;
                if (x * x + y * y > 4.0) break;
            }
            total += n;
        }
    }
    show(total);
    return 0;
}
