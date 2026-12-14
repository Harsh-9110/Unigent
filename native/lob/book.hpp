#pragma once

#include <algorithm>
#include <cstdint>
#include <iterator>
#include <list>
#include <map>
#include <string_view>
#include <unordered_map>
#include <unordered_set>
#include <vector>

namespace lob {
using Int = std::int64_t;

struct Command {
    char op;
    Int id;
    char side = '-';
    Int price = 0;
    Int qty = 0;
};

struct Trade {
    Int maker, taker, price, qty;
};

struct Reply {
    std::string_view status;
    std::vector<Trade> trades{};
};

class Book {
    struct Resting {
        Int id, qty;
    };
    using Queue = std::list<Resting>;
    using Levels = std::map<Int, Queue>;

    struct Location {
        char side;
        Levels::iterator level;
        Queue::iterator order;
    };

    Levels bids_, asks_;
    std::unordered_set<Int> seen_;
    std::unordered_map<Int, Location> live_;

    Levels& levels(char side) { return side == 'B' ? bids_ : asks_; }

    void unlink(Int id, Location loc) {
        auto& queue = loc.level->second;
        queue.erase(loc.order);
        if (queue.empty()) levels(loc.side).erase(loc.level);
        live_.erase(id);
    }

    Reply match(const Command& c, char side) {
        Reply result{"OK"};
        const bool buying = side == 'B';
        auto& opposite = buying ? asks_ : bids_;
        Int left = c.qty;
        while (left && !opposite.empty()) {
            auto best = buying ? opposite.begin() : std::prev(opposite.end());
            const Int price = best->first;
            if (buying ? price > c.price : price < c.price) break;

            auto& queue = best->second;
            auto& maker = queue.front();
            const Int take = std::min(left, maker.qty);
            result.trades.push_back({maker.id, c.id, price, take});
            left -= take;
            maker.qty -= take;
            if (!maker.qty) {
                live_.erase(maker.id);
                queue.pop_front();
                if (queue.empty()) opposite.erase(best);
            }
        }
        if (left) {
            auto level = levels(side).try_emplace(c.price).first;
            auto order = level->second.insert(level->second.end(), {c.id, left});
            live_.emplace(c.id, Location{side, level, order});
        }
        return result;
    }

public:
    Book() = default;
    // Iterators in live_ belong to this instance's price levels.
    Book(const Book&) = delete;
    Book& operator=(const Book&) = delete;

    Reply apply(const Command& c) {
        if (c.id <= 0) return {"INVALID"};
        if (c.op == 'C') {
            if (c.side != '-' || c.price || c.qty) return {"INVALID"};
            auto found = live_.find(c.id);
            if (found == live_.end()) return {"UNKNOWN"};
            unlink(c.id, found->second);
            return {"OK"};
        }

        if (c.price <= 0 || c.qty <= 0) return {"INVALID"};
        if (c.op == 'A' && (c.side == 'B' || c.side == 'S')) {
            if (!seen_.insert(c.id).second) return {"DUPLICATE"};
            return match(c, c.side);
        }
        if (c.op != 'M' || c.side != '-') return {"INVALID"};
        auto found = live_.find(c.id);
        if (found == live_.end()) return {"UNKNOWN"};
        const auto loc = found->second;
        if (loc.level->first == c.price && c.qty <= loc.order->qty) {
            loc.order->qty = c.qty;
            return {"OK"};
        }
        unlink(c.id, loc);
        return match(c, loc.side);
    }

    template<class Emit>
    void snapshot(Emit emit) const {
        for (auto it = bids_.rbegin(); it != bids_.rend(); ++it)
            for (auto order : it->second) emit('B', it->first, order.id, order.qty);
        for (const auto& [price, queue] : asks_)
            for (auto order : queue) emit('S', price, order.id, order.qty);
    }
};
} // namespace lob
