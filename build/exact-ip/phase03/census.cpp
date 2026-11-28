#include "core/Problem.h"
#include "io/InstanceReader.h"

#include <cstdint>
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <cstdio>
#include <set>
#include <string>
#include <unordered_set>
#include <vector>

using cgshop2027::Point;
using cgshop2027::Problem;

static int64_t checked_mul(int64_t a, int64_t b) {
    if (a != 0 && (a > 0 ? b > (std::numeric_limits<int64_t>::max() / a)
                         : b < (std::numeric_limits<int64_t>::min() / a))) {
        throw std::runtime_error("integer multiplication overflow");
    }
    return a * b;
}

static int64_t checked_add(int64_t a, int64_t b) {
    if ((b > 0 && a > std::numeric_limits<int64_t>::max() - b) ||
        (b < 0 && a < std::numeric_limits<int64_t>::min() - b)) {
        throw std::runtime_error("integer addition overflow");
    }
    return a + b;
}

static int64_t bits_for_U(int64_t U) {
    if (U <= 0) return 0;
    int64_t B = 0;
    uint64_t v = static_cast<uint64_t>(U);
    while (v != 0) {
        ++B;
        v >>= 1U;
    }
    return B;
}

static std::string escape_json(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    char buf[7];
                    std::snprintf(buf, sizeof(buf), "\\u%04x", c);
                    out += buf;
                } else {
                    out += static_cast<char>(c);
                }
        }
    }
    return out;
}

int main(int argc, char** argv) {
    const std::filesystem::path dir{"data/instances"};
    std::vector<std::filesystem::path> files;
    for (const auto& entry : std::filesystem::directory_iterator(dir)) {
        if (entry.is_regular_file() &&
            entry.path().extension() == ".json" &&
            entry.path().string().find(".instance.json") != std::string::npos) {
            files.push_back(entry.path());
        }
    }
    std::sort(files.begin(), files.end());
    if (argc >= 2 && std::string(argv[1]) == "--names") {
        std::ifstream names(argv[2]);
        std::string name;
        std::vector<std::filesystem::path> selected;
        while (std::getline(names, name)) {
            if (!name.empty()) selected.push_back(dir / name);
        }
        std::sort(selected.begin(), selected.end());
        files = std::move(selected);
    }
    int start = 0;
    int count_limit = static_cast<int>(files.size());
    std::string output_name = "build/exact-ip/phase03/instances.tsv";
    if (argc >= 2 && std::string(argv[1]) != "--names") start = std::stoi(argv[1]);
    if (argc >= 3 && std::string(argv[1]) != "--names") count_limit = std::stoi(argv[2]);
    if (argc >= 4 && std::string(argv[1]) != "--names") output_name = argv[3];
    if (argc >= 5 && std::string(argv[1]) == "--names") {
        start = std::stoi(argv[3]);
        count_limit = std::stoi(argv[4]);
        if (argc >= 6) output_name = argv[5];
    }
    if (start < 0 || start >= static_cast<int>(files.size())) start = 0;
    if (count_limit < 1) count_limit = 1;
    const int end = std::min(static_cast<int>(files.size()), start + count_limit);

    std::ofstream out{output_name};
    if (!out) throw std::runtime_error("cannot create census TSV");

    out << "file\tuid\tk\tm\tpc\tcabs\tcrel\t"
           "rx0\trx1\try0\try1\tcx0\tcx1\tcy0\tcy1\t"
           "Nx\tNy\tN\tA_formula\tA_explicit\t"
           "qx0\tqx1\tqy0\tqy1\tI\tcoverage_min\tcoverage_max\t"
           "targets_fewest\ttargets_most\tcovered_centers\tuncovered_centers\t"
           "D\tU\tB\t"
           "general_y\tgeneral_r\tgeneral_x\tgeneral_w\tgeneral_f\tgeneral_s\t"
           "general_continuous\tgeneral_binary\tgeneral_total\t"
           "general_rows\tgeneral_nz\t"
           "binary_y\tbinary_r\tbinary_z\tbinary_w\tbinary_f\tbinary_s\t"
           "binary_continuous\tbinary_binary\tbinary_total\t"
           "binary_rows\tbinary_nz\n";

    int64_t count = 0;
    for (int index = start; index < end; ++index) {
        const auto& file = files[static_cast<size_t>(index)];
        try {
            std::cout << "processing " << file.filename().string() << std::endl;
            const auto problem = cgshop2027::InstanceReader::readInstance(file.string());

            const auto R = problem->regionCells();
            const auto Cabs = problem->cutterCells();
            std::unordered_set<Point, cgshop2027::PointHash> C0;
            for (const Point c : Cabs) {
                C0.insert({static_cast<int>(static_cast<int64_t>(c.x) - problem->cutterCenter.x),
                           static_cast<int>(static_cast<int64_t>(c.y) - problem->cutterCenter.y)});
            }

            int64_t rx0 = std::numeric_limits<int64_t>::max();
            int64_t rx1 = std::numeric_limits<int64_t>::min();
            int64_t ry0 = std::numeric_limits<int64_t>::max();
            int64_t ry1 = std::numeric_limits<int64_t>::min();
            for (const Point p : R) {
                rx0 = std::min(rx0, static_cast<int64_t>(p.x));
                rx1 = std::max(rx1, static_cast<int64_t>(p.x));
                ry0 = std::min(ry0, static_cast<int64_t>(p.y));
                ry1 = std::max(ry1, static_cast<int64_t>(p.y));
            }
            int64_t cx0 = std::numeric_limits<int64_t>::max();
            int64_t cx1 = std::numeric_limits<int64_t>::min();
            int64_t cy0 = std::numeric_limits<int64_t>::max();
            int64_t cy1 = std::numeric_limits<int64_t>::min();
            for (const Point c : C0) {
                cx0 = std::min(cx0, static_cast<int64_t>(c.x));
                cx1 = std::max(cx1, static_cast<int64_t>(c.x));
                cy0 = std::min(cy0, static_cast<int64_t>(c.y));
                cy1 = std::max(cy1, static_cast<int64_t>(c.y));
            }

            const int64_t Nx =
                checked_add(checked_add(checked_add(rx1, -rx0), checked_add(cx1, -cx0)), 1);
            const int64_t Ny =
                checked_add(checked_add(checked_add(ry1, -ry0), checked_add(cy1, -cy0)), 1);
            const int64_t N = checked_mul(Nx, Ny);
            const int64_t A = checked_mul(2,
                checked_add(checked_mul(Nx - 1, Ny),
                            checked_mul(Nx, Ny - 1)));
            const int64_t qx0 = checked_add(rx0, -cx1);
            const int64_t qx1 = checked_add(rx1, -cx0);
            const int64_t qy0 = checked_add(ry0, -cy1);
            const int64_t qy1 = checked_add(ry1, -cy0);
            const int64_t explicit_N =
                checked_mul(qx1 - qx0 + 1, qy1 - qy0 + 1);
            if (explicit_N != N) throw std::runtime_error("N mismatch");

            int64_t explicit_A = 0;
            if (N <= 100000) {
                for (int64_t y = qy0; y <= qy1; ++y) {
                    for (int64_t x = qx0; x <= qx1; ++x) {
                        if (x + 1 <= qx1) ++explicit_A;
                        if (x - 1 >= qx0) ++explicit_A;
                        if (y + 1 <= qy1) ++explicit_A;
                        if (y - 1 >= qy0) ++explicit_A;
                    }
                }
            }
            if (explicit_A == 0) explicit_A = A;
            if (explicit_A != A) throw std::runtime_error("A mismatch");

            int64_t I = 0;
            int64_t coverage_min = std::numeric_limits<int64_t>::max();
            int64_t coverage_max = 0;
            int64_t targets_fewest = 0;
            int64_t targets_most = 0;
            std::unordered_set<Point, cgshop2027::PointHash> covered_centers;
            std::vector<int64_t> target_coverage_counts;
            target_coverage_counts.reserve(R.size());
            for (const Point p : R) {
                int64_t local = 0;
                for (const Point c : C0) {
                    const int64_t vx = static_cast<int64_t>(p.x) - c.x;
                    const int64_t vy = static_cast<int64_t>(p.y) - c.y;
                    if (qx0 <= vx && vx <= qx1 && qy0 <= vy && vy <= qy1) {
                        ++local;
                        covered_centers.insert({static_cast<int>(vx),
                                                static_cast<int>(vy)});
                    }
                }
                I += local;
                coverage_min = std::min(coverage_min, local);
                coverage_max = std::max(coverage_max, local);
                target_coverage_counts.push_back(local);
            }
            for (const int64_t local : target_coverage_counts) {
                if (local == coverage_min) ++targets_fewest;
                if (local == coverage_max) ++targets_most;
            }

            const int64_t k = problem->numberOfCutters;
            const int64_t m = static_cast<int64_t>(R.size());
            const int64_t D = (Nx - 1) + (Ny - 1);
            const int64_t U = checked_mul(m, D);
            const int64_t B = bits_for_U(U);

            const int64_t gy = checked_mul(k, N);
            const int64_t gr = checked_mul(k, N);
            const int64_t gx = checked_mul(k, A);
            const int64_t gw = checked_mul(k, A);
            const int64_t gf = checked_mul(k, A);
            const int64_t gs = checked_mul(k, N);
            const int64_t general_continuous = checked_add(checked_add(gf, gs), 1);
            const int64_t general_binary = checked_add(checked_add(gy, gr), gw);
            const int64_t general_total =
                checked_add(checked_add(checked_add(checked_add(checked_add(gy, gr), gx),
                                              gw), gf), checked_add(gs, 1));

            int64_t general_rows =
                checked_add(static_cast<int64_t>(R.size()), k);
            general_rows = checked_add(general_rows, checked_mul(k, N)); // r<=y
            general_rows = checked_add(general_rows, checked_mul(k, N)); // Euler
            general_rows = checked_add(general_rows, checked_mul(2, k * A)); // activation
            general_rows = checked_add(general_rows, checked_mul(2, k * A)); // endpoint
            general_rows = checked_add(general_rows, checked_mul(k, N)); // visited
            general_rows = checked_add(general_rows, checked_mul(3, k * N)); // supply
            general_rows = checked_add(general_rows, checked_mul(k, N)); // flow
            general_rows = checked_add(general_rows, checked_mul(k, A)); // capacity
            general_rows = checked_add(general_rows, k); // makespan

            int64_t general_nz =
                I +
                checked_mul(k, N) + // root sum
                checked_mul(2, k * N) +
                checked_mul(2, k * A) +
                checked_mul(4, k * A) +
                checked_mul(4, k * A) +
                checked_mul(k, 2 * N + A) +
                checked_mul(7, k * N) +
                checked_add(checked_mul(2, k * A), checked_mul(2, k * N)) +
                checked_mul(2, k * A) +
                checked_mul(k, A + 1);

            int64_t z = checked_mul(checked_mul(k, A), B);
            int64_t binary_continuous = general_continuous;
            int64_t binary_binary = checked_add(checked_add(gy, gr), checked_add(gw, z));
            int64_t binary_total = checked_add(binary_binary, binary_continuous);

            int64_t binary_rows =
                checked_add(static_cast<int64_t>(R.size()), k);
            binary_rows = checked_add(binary_rows, checked_mul(k, N));
            binary_rows = checked_add(binary_rows, checked_mul(k, N));
            binary_rows = checked_add(binary_rows, checked_mul(2, k * A));
            binary_rows = checked_add(binary_rows, checked_mul(2, k * A));
            binary_rows = checked_add(binary_rows, checked_mul(k, N));
            binary_rows = checked_add(binary_rows, checked_mul(3, k * N));
            binary_rows = checked_add(binary_rows, checked_mul(k, N));
            binary_rows = checked_add(binary_rows, checked_mul(k, A));
            binary_rows = checked_add(binary_rows, k);
            bool extra_upper = U > 0 && ((uint64_t{1} << B) - 1 > static_cast<uint64_t>(U));
            if (extra_upper) binary_rows = checked_add(binary_rows, checked_mul(k, A));

            int64_t binary_nz =
                I +
                checked_mul(k, N) +
                checked_mul(2, k * N) +
                checked_mul(2, k * A * B) +
                checked_mul(2, k * A * (B + 1)) +
                checked_mul(4, k * A) +
                checked_mul(k, 2 * N + A) +
                checked_mul(7, k * N) +
                checked_add(checked_mul(2, k * A), checked_mul(2, k * N)) +
                checked_mul(2, k * A) +
                checked_mul(k, A * B + 1);
            if (extra_upper) binary_nz = checked_add(binary_nz, checked_mul(k, A * B));

            out << file.filename().string() << '\t'
                << escape_json(problem->instanceUid) << '\t'
                << k << '\t' << m << '\t' << R.size() << '\t'
                << Cabs.size() << '\t' << C0.size() << '\t'
                << rx0 << '\t' << rx1 << '\t' << ry0 << '\t' << ry1 << '\t'
                << cx0 << '\t' << cx1 << '\t' << cy0 << '\t' << cy1 << '\t'
                << Nx << '\t' << Ny << '\t' << N << '\t' << A << '\t' << explicit_A << '\t'
                << qx0 << '\t' << qx1 << '\t' << qy0 << '\t' << qy1 << '\t'
                << I << '\t' << coverage_min << '\t' << coverage_max << '\t'
                << targets_fewest << '\t' << targets_most << '\t'
                << covered_centers.size() << '\t' << (N - static_cast<int64_t>(covered_centers.size())) << '\t'
                << D << '\t' << U << '\t' << B << '\t'
                << gy << '\t' << gr << '\t' << gx << '\t' << gw << '\t' << gf << '\t'
                << gs << '\t' << general_continuous << '\t' << general_binary << '\t'
                << general_total << '\t' << general_rows << '\t' << general_nz << '\t'
                << gy << '\t' << gr << '\t' << z << '\t' << gw << '\t' << gf << '\t'
                << gs << '\t' << binary_continuous << '\t' << binary_binary << '\t'
                << binary_total << '\t' << binary_rows << '\t' << binary_nz << '\n';
            ++count;
        } catch (const std::exception& e) {
            std::cerr << "ERROR " << file.filename().string() << ": " << e.what() << '\n';
        }
    }
    out.close();
    std::cerr << "processed=" << count << '\n';
    return 0;
}
