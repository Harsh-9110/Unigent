#include "book.hpp"
#include "measure.hpp"

#include <charconv>
#include <iostream>
#include <sstream>
#include <string>

namespace {
using namespace lob;

bool number(std::istream& in, Int& value) {
    std::string token;
    if (!(in >> token)) return false;
    auto end = token.data() + token.size();
    auto result = std::from_chars(token.data(), end, value);
    return result.ec == std::errc{} && result.ptr == end;
}

bool parse(const std::string& line, Command& c) {
    std::istringstream in(line);
    std::string op, side, extra;
    if (!(in >> op) || op.size() != 1 || !number(in, c.id)) return false;
    c.op = op.front();
    if (c.op == 'A') {
        if (!(in >> side) || side.size() != 1) return false;
        c.side = side.front();
    } else if (c.op != 'M' && c.op != 'C') {
        return false;
    }
    if (c.op != 'C' && (!number(in, c.price) || !number(in, c.qty))) return false;
    return !(in >> extra);
}

void replay(const std::vector<Command>& commands, bool audit) {
    Book book;
    std::size_t seq = 0;
    const auto emit = [&](char side, Int price, Int id, Int qty) {
        std::cout << "S " << seq << ' ' << side << ' ' << price << ' ' << id << ' ' << qty << '\n';
    };
    for (const auto& cmd : commands) {
        const auto reply = book.apply(cmd);
        std::cout << "R " << ++seq << ' ' << reply.status << '\n';
        for (const auto& t : reply.trades)
            std::cout << "T " << seq << ' ' << t.maker << ' ' << t.taker << ' '
                      << t.price << ' ' << t.qty << '\n';
        if (audit) book.snapshot(emit);
    }
    if (!audit) book.snapshot(emit);
}
} // namespace

int main(int argc, char** argv) {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    const std::string_view mode = argc > 1 ? argv[1] : "";
    if (argc > 2 || (!mode.empty() && mode != "--audit" && mode != "--measure")) return 2;
    std::vector<lob::Command> commands;
    for (std::string line; std::getline(std::cin, line);) {
        lob::Command cmd{};
        if (!parse(line, cmd)) {
            std::cerr << "Malformed command at line " << commands.size() + 1 << '\n';
            return 2;
        }
        commands.push_back(cmd);
    }
    if (mode == "--measure") timing::measure(commands);
    else replay(commands, mode == "--audit");
}
