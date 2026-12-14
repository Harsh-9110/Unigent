#pragma once

#include "book.hpp"
#include <chrono>
#include <iostream>
#include <stdexcept>
#include <utility>

namespace timing {
using Clock = std::chrono::steady_clock;
using Nanos = std::chrono::nanoseconds;

inline auto batch(const std::vector<lob::Command>& commands) {
    lob::Book book;
    std::size_t trades = 0;
    const auto start = Clock::now();
    for (const auto& c : commands) trades += book.apply(c).trades.size();
    const auto elapsed = std::chrono::duration_cast<Nanos>(Clock::now() - start);
    return std::pair{elapsed.count(), trades};
}

inline void measure(const std::vector<lob::Command>& commands) {
    const auto warm = batch(commands).second;
    const auto [elapsed, total] = batch(commands);
    lob::Book book;
    std::vector<Nanos::rep> samples(commands.size());
    std::size_t count = 0, i = 0;
    for (const auto& c : commands) {
        const auto start = Clock::now();
        const auto reply = book.apply(c);
        samples[i++] = std::chrono::duration_cast<Nanos>(Clock::now() - start).count();
        count += reply.trades.size();
    }
    if (warm != total || total != count) throw std::logic_error("inconsistent trial");
    std::cout << elapsed << ' ' << total << '\n';
    for (const auto sample : samples) std::cout << sample << '\n';
}
} // namespace timing
