extern "C" int putchar(int);
void digits(unsigned long v) {
    if (v >= 10) digits(v / 10);
    putchar('0' + static_cast<int>(v % 10));
}
void show(unsigned long v) { digits(v); putchar('\n'); }
double u[1500], v[1500], t[1500];
double el(int i, int j) { return 1.0 / ((i + j) * (i + j + 1) / 2 + i + 1); }
void mul(double* in, double* out, int tr) {
    for (int i = 0; i < 1500; i++) {
        double s = 0;
        for (int j = 0; j < 1500; j++) s += (tr ? el(j, i) : el(i, j)) * in[j];
        out[i] = s;
    }
}
int main() {
    for (int i = 0; i < 1500; i++) u[i] = 1.0;
    for (int k = 0; k < 6; k++) { mul(u, t, 0); mul(t, v, 1); mul(v, t, 0); mul(t, u, 1); 
        double s = 0; for (int i = 0; i < 1500; i++) s += u[i]; for (int i = 0; i < 1500; i++) u[i] = u[i] / s; }
    double a = 0, b = 0;
    for (int i = 0; i < 1500; i++) { a += u[i] * v[i]; b += v[i] * v[i]; }
    show(static_cast<unsigned long>(a / b * 1000000.0));
    return 0;
}
