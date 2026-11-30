#include "NativeMemoryTrace.h"

#include "LinearModel.h"

#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <stdexcept>
#include <string>
#include <sys/resource.h>
#include <unistd.h>

#ifdef __APPLE__
#include <mach/mach.h>
#endif

namespace cgshop::solvers::scip {

namespace {

std::optional<std::uint64_t> current_resident_bytes()
{
#ifdef __APPLE__
    mach_task_basic_info_data_t info{};
    mach_msg_type_number_t count = MACH_TASK_BASIC_INFO_COUNT;
    if(task_info(mach_task_self(), MACH_TASK_BASIC_INFO,
                 reinterpret_cast<task_info_t>(&info), &count) == KERN_SUCCESS)
        return static_cast<std::uint64_t>(info.resident_size);
#endif
    return std::nullopt;
}

std::optional<std::uint64_t> high_water_rss_bytes()
{
    rusage usage{};
    if(getrusage(RUSAGE_SELF, &usage) != 0 || usage.ru_maxrss < 0)
        return std::nullopt;
#ifdef __APPLE__
    return static_cast<std::uint64_t>(usage.ru_maxrss);
#else
    return static_cast<std::uint64_t>(usage.ru_maxrss) * 1024U;
#endif
}

template <typename T>
void write_optional(std::ofstream& output, const std::optional<T>& value)
{
    if(value)
        output << *value;
    else
        output << "null";
}

} // namespace

NativeMemoryTrace& NativeMemoryTrace::instance()
{
    static NativeMemoryTrace trace;
    return trace;
}

NativeMemoryTrace::NativeMemoryTrace()
    : start_(std::chrono::steady_clock::now())
{
    if(const char* path = std::getenv("CGSHOP_NATIVE_MEMORY_TRACE"))
        path_ = path;
}

bool NativeMemoryTrace::enabled() const noexcept
{
    return !path_.empty();
}

void NativeMemoryTrace::set_model_dimensions(const LinearModel& model)
{
    model_variables_ = model.variables.size();
    model_constraints_ = model.constraints.size();
    std::size_t nonzeros = 0;
    for(const auto& item : model.constraints)
        nonzeros += item.second.coefficients.size();
    model_nonzeros_ = nonzeros;
}

void NativeMemoryTrace::record(
    const std::string& stage,
    std::optional<int> scip_variables,
    std::optional<int> scip_constraints,
    std::optional<std::size_t> transient_bytes) const
{
    if(!enabled())
        return;

    const auto now = std::chrono::steady_clock::now();
    const double elapsed_ms =
        std::chrono::duration<double, std::milli>(now - start_).count();
    std::ofstream output(path_, std::ios::out | std::ios::app);
    if(!output)
        throw std::runtime_error("could not open native memory trace: " + path_);

    output << std::setprecision(12)
           << "{\"elapsed_ms\":" << elapsed_ms
           << ",\"stage\":\"" << stage
           << "\",\"pid\":" << static_cast<long long>(getpid())
           << ",\"current_resident_bytes\":";
    write_optional(output, current_resident_bytes());
    output << ",\"process_high_water_rss_bytes\":";
    write_optional(output, high_water_rss_bytes());
    output << ",\"model_variables\":";
    write_optional(output, model_variables_);
    output << ",\"model_constraints\":";
    write_optional(output, model_constraints_);
    output << ",\"model_nonzeros\":";
    write_optional(output, model_nonzeros_);
    output << ",\"scip_variables\":";
    write_optional(output, scip_variables);
    output << ",\"scip_constraints\":";
    write_optional(output, scip_constraints);
    output << ",\"transient_bytes\":";
    write_optional(output, transient_bytes);
    output << "}\n";
    output.flush();
    if(!output)
        throw std::runtime_error("could not flush native memory trace: " + path_);
}

} // namespace cgshop::solvers::scip
