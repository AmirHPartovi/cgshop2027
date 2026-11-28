#include "core/Problem.h"
#include "io/InstanceReader.h"

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <limits>
#include <stdexcept>
#include <string>
#include <unordered_set>
#include <vector>

using cgshop2027::Point;

static int64_t checked_add(int64_t a, int64_t b) {
    if ((b > 0 && a > std::numeric_limits<int64_t>::max() - b) ||
        (b < 0 && a < std::numeric_limits<int64_t>::min() - b))
        throw std::runtime_error("integer addition overflow");
    return a + b;
}

static int64_t checked_mul(int64_t a, int64_t b) {
    if (a != 0 && (a > 0 ? b > std::numeric_limits<int64_t>::max() / a
                         : b < std::numeric_limits<int64_t>::min() / a))
        throw std::runtime_error("integer multiplication overflow");
    return a * b;
}

static int64_t bits_for_U(int64_t U) {
    int64_t bits = 0;
    uint64_t v = static_cast<uint64_t>(U);
    while (v) {
        ++bits;
        v >>= 1U;
    }
    return bits;
}

int main() {
    const std::filesystem::path incomplete =
        "build/exact-ip/phase03/resume/INCOMPLETE.tsv";
    std::ifstream input(incomplete);
    if (!input) throw std::runtime_error("cannot read INCOMPLETE.tsv");
    std::string line;
    std::getline(input, line);
    std::vector<std::string> names;
    while (std::getline(input, line)) {
        if (line.empty()) continue;
        names.push_back(line.substr(0, line.find('\t')));
    }

    const std::filesystem::path output =
        "build/exact-ip/phase03/resume/COMPLETED-NEW.tsv";
    const std::filesystem::path temp =
        "build/exact-ip/phase03/resume/COMPLETED-NEW.tsv.tmp";
    std::ofstream out(temp);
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

    int64_t completed = 0;
    for (const std::string& name : names) {
        try {
            const std::filesystem::path file =
                std::filesystem::path("data/instances") / name;
            const auto problem =
                cgshop2027::InstanceReader::readInstance(file.string());
            const auto R = problem->regionCells();
            const auto Cabs = problem->cutterCells();
            std::unordered_set<Point, cgshop2027::PointHash> C0;
            for (const Point c : Cabs) {
                C0.insert({static_cast<int>(static_cast<int64_t>(c.x) -
                                             problem->cutterCenter.x),
                           static_cast<int>(static_cast<int64_t>(c.y) -
                                             problem->cutterCenter.y)});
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
                checked_add(checked_add(checked_add(rx1, -rx0),
                                       checked_add(cx1, -cx0)), 1);
            const int64_t Ny =
                checked_add(checked_add(checked_add(ry1, -ry0),
                                       checked_add(cy1, -cy0)), 1);
            const int64_t N = checked_mul(Nx, Ny);
            const int64_t A = checked_mul(2,
                checked_add(checked_mul(Nx - 1, Ny),
                            checked_mul(Nx, Ny - 1)));
            const int64_t qx0 = checked_add(rx0, -cx1);
            const int64_t qx1 = checked_add(rx1, -cx0);
            const int64_t qy0 = checked_add(ry0, -cy1);
            const int64_t qy1 = checked_add(ry1, -cy0);

            if (checked_mul(qx1 - qx0 + 1, qy1 - qy0 + 1) != N)
                throw std::runtime_error("explicit N formula mismatch");

            std::unordered_set<Point, cgshop2027::PointHash> difference;
            for (const Point p : R) {
                for (const Point c : C0) {
                    const int64_t vx = static_cast<int64_t>(p.x) - c.x;
                    const int64_t vy = static_cast<int64_t>(p.y) - c.y;
                    if (qx0 <= vx && vx <= qx1 &&
                        qy0 <= vy && vy <= qy1) {
                        difference.insert({static_cast<int>(vx),
                                           static_cast<int>(vy)});
                    }
                }
            }

            const int64_t I = checked_mul(static_cast<int64_t>(R.size()),
                                           static_cast<int64_t>(C0.size()));
            const int64_t covered = static_cast<int64_t>(difference.size());
            const int64_t uncovered = checked_add(N, -covered);
            if (I < 0 || covered < 0 || uncovered < 0)
                throw std::runtime_error("invalid coverage cardinality");

            int64_t coverage_min = std::numeric_limits<int64_t>::max();
            int64_t coverage_max = 0;
            int64_t targets_fewest = 0;
            int64_t targets_most = 0;
            for (const Point p : R) {
                int64_t local = 0;
                for (const Point c : C0) {
                    const int64_t vx = static_cast<int64_t>(p.x) - c.x;
                    const int64_t vy = static_cast<int64_t>(p.y) - c.y;
                    if (qx0 <= vx && vx <= qx1 &&
                        qy0 <= vy && vy <= qy1) ++local;
                }
                coverage_min = std::min(coverage_min, local);
                coverage_max = std::max(coverage_max, local);
            }
            for (const Point p : R) {
                int64_t local = 0;
                for (const Point c : C0) {
                    const int64_t vx = static_cast<int64_t>(p.x) - c.x;
                    const int64_t vy = static_cast<int64_t>(p.y) - c.y;
                    if (qx0 <= vx && vx <= qx1 &&
                        qy0 <= vy && vy <= qy1) ++local;
                }
                if (local == coverage_min) ++targets_fewest;
                if (local == coverage_max) ++targets_most;
            }

            const int64_t k = problem->numberOfCutters;
            const int64_t m = static_cast<int64_t>(R.size());
            const int64_t D = checked_add(Nx - 1, Ny - 1);
            const int64_t U = checked_mul(m, D);
            const int64_t B = bits_for_U(U);

            const int64_t gy = checked_mul(k, N);
            const int64_t gr = checked_mul(k, N);
            const int64_t gx = checked_mul(k, A);
            const int64_t gw = checked_mul(k, A);
            const int64_t gf = checked_mul(k, A);
            const int64_t gs = checked_mul(k, N);
            const int64_t gc = checked_add(gf + gs, 1);
            const int64_t gb = gy + gr + gw;
            const int64_t gt = gy + gr + gx + gw + gf + gs + 1;

            const int64_t gr_rows = m + k + k*N + k*N + 2*k*A +
                                     2*k*A + k*N + 3*k*N + k*N + k*A + k;
            const int64_t gr_nz =
                I + k*N + 2*k*N + 2*k*A + 4*k*A + 4*k*A +
                k*(2*N+A) + 7*k*N + 2*k*A + 2*k*N +
                2*k*A + k*(A+1);

            const int64_t z = checked_mul(k*A, B);
            const int64_t bc = gc;
            const int64_t bb = gy + gr + gw + z;
            const int64_t bt = bc + bb;
            const bool extra = U > 0 && ((uint64_t(1) << B) - 1 >
                                         static_cast<uint64_t>(U));
            int64_t br = m + k + k*N + k*N + k*N + 2*k*A + 2*k*A +
                         k*N + 3*k*N + k*N + k*A + k;
            if (extra) br += k*A;
            int64_t bn =
                I + k*N + 2*k*N + 2*k*A*B + 2*k*A*(B+1) +
                4*k*A + k*(2*N+A) + 7*k*N + 2*k*A + 2*k*N +
                2*k*A + k*(A*B+1);
            if (extra) bn += k*A*B;

            out << name << '\t' << problem->instanceUid << '\t'
                << k << '\t' << m << '\t' << R.size() << '\t'
                << Cabs.size() << '\t' << C0.size() << '\t'
                << rx0 << '\t' << rx1 << '\t' << ry0 << '\t' << ry1 << '\t'
                << cx0 << '\t' << cx1 << '\t' << cy0 << '\t' << cy1 << '\t'
                << Nx << '\t' << Ny << '\t' << N << '\t' << A << '\t' << A << '\t'
                << qx0 << '\t' << qx1 << '\t' << qy0 << '\t' << qy1 << '\t'
                << I << '\t' << coverage_min << '\t' << coverage_max << '\t'
                << targets_fewest << '\t' << targets_most << '\t'
                << covered << '\t' << uncovered << '\t'
                << D << '\t' << U << '\t' << B << '\t'
                << gy << '\t' << gr << '\t' << gx << '\t' << gw << '\t'
                << gf << '\t' << gs << '\t' << gc << '\t' << gb << '\t'
                << gt << '\t' << gr_rows << '\t' << gr_nz << '\t'
                << gy << '\t' << gr << '\t' << z << '\t' << gw << '\t'
                << gf << '\t' << gs << '\t' << bc << '\t' << bb << '\t'
                << bt << '\t' << br << '\t' << bn << '\n';
            out.flush();
            ++completed;
        } catch (const std::exception& error) {
            std::ofstream log("build/exact-ip/phase03/resume/INCOMPLETE.tsv.log",
                              std::ios::app);
            log << name << "\t" << error.what() << "\n";
        }
    }
    out.close();
    std::error_code ec;
    std::filesystem::rename(temp, output, ec);
    if (ec) throw std::runtime_error("atomic rename failed");
    return completed == static_cast<int64_t>(names.size()) ? 0 : 2;
}
