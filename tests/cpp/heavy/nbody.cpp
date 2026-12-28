extern "C" int putchar(int);
void digits(unsigned long v) {
    if (v >= 10) digits(v / 10);
    putchar('0' + static_cast<int>(v % 10));
}
void show(unsigned long v) { digits(v); putchar('\n'); }
double x[5], y[5], z[5], vx[5], vy[5], vz[5], m[5];
double root(double v) { double g = v > 1.0 ? v : 1.0; for (int i = 0; i < 12; i++) g = 0.5 * (g + v / g); return g; }
int main() {
    for (int i = 0; i < 5; i++) { x[i] = i * 1.3; y[i] = i * 0.7 - 1.0; z[i] = i * 0.2; vx[i] = 0.01 * i; vy[i] = -0.005 * i; vz[i] = 0.002; m[i] = 1.0 + i * 0.1; }
    for (int s = 0; s < 200000; s++) {
        for (int i = 0; i < 5; i++)
            for (int j = i + 1; j < 5; j++) {
                double dx = x[i] - x[j], dy = y[i] - y[j], dz = z[i] - z[j];
                double d2 = dx * dx + dy * dy + dz * dz + 0.01;
                double f = 0.001 / (d2 * root(d2));
                vx[i] -= dx * m[j] * f; vy[i] -= dy * m[j] * f; vz[i] -= dz * m[j] * f;
                vx[j] += dx * m[i] * f; vy[j] += dy * m[i] * f; vz[j] += dz * m[i] * f;
            }
        for (int i = 0; i < 5; i++) { x[i] += 0.001 * vx[i]; y[i] += 0.001 * vy[i]; z[i] += 0.001 * vz[i]; }
    }
    double e = 0;
    for (int i = 0; i < 5; i++) e += x[i] * x[i] + y[i] * y[i] + z[i] * z[i];
    show(static_cast<unsigned long>(e * 1000.0));
    return 0;
}
