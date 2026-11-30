#pragma once

#include <chrono>
#include <cstddef>
#include <optional>
#include <string>

namespace cgshop::solvers::scip {

struct LinearModel;

class NativeMemoryTrace {
public:
    static NativeMemoryTrace& instance();

    bool enabled() const noexcept;
    void set_model_dimensions(const LinearModel& model);
    void record(const std::string& stage,
                std::optional<int> scip_variables = std::nullopt,
                std::optional<int> scip_constraints = std::nullopt,
                std::optional<std::size_t> transient_bytes = std::nullopt) const;

private:
    NativeMemoryTrace();

    std::string path_;
    std::chrono::steady_clock::time_point start_;
    std::optional<std::size_t> model_variables_;
    std::optional<std::size_t> model_constraints_;
    std::optional<std::size_t> model_nonzeros_;
};

} // namespace cgshop::solvers::scip
