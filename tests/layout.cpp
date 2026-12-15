#include "layout.hpp"
#include <cassert>
#include <cstdio>
#include <string>

using namespace stagein;
static Layout example(bool tangent, bool padded = false) {
    Layout l{};
    auto add = [&](const char *name, uint32_t format, uint32_t offset) {
        l.names[l.count] = name;
        l.elements[l.count++] = {0, format, 0, offset, 0, 0};
    };
    add("POSITION", 6, 0);
    add("NORMAL", 6, 12);
    if (tangent) add("TANGENT", 6, 24);
    add("BLENDINDICES", 30, tangent || padded ? 36 : 24);
    add("TEXCOORD", 34, tangent || padded ? 40 : 28);
    return l;
}

int main() {
    const std::string head = R"({"ShaderType":"Vertex","state":{"instance_id_index":2,"needs_draw_params":false,"vertex_id_index":1,)";
    auto full = head + withTangent + "}}";
    auto compact = head + withoutTangent + "}}";
    assert(match(classify(example(true)), full.c_str()) == Variant::Full);
    assert(match(classify(example(false)), compact.c_str()) == Variant::Compact);
    assert(match(classify(example(false, true)), compact.c_str()) == Variant::Padded);
    assert(match(classify(example(true)), compact.c_str()) == Variant::Padded);
    assert(match(classify(example(false)), full.c_str()) == Variant::Unknown);
    assert(match(Variant::Full, nullptr) == Variant::Unknown);
    for (auto word : {"Vertex", "false", "blendindices0", "Float", "columnCount", "vertex_id_index"}) {
        auto altered = full;
        altered[altered.find(word)] = 'X';
        assert(match(Variant::Full, altered.c_str()) == Variant::Unknown);
    }
    int negatives = 0;
    for (auto layout : {example(true), example(false), example(false, true)}) {
        auto reject = [&](const Layout &l) {
            assert(classify(l) == Variant::Unknown);
            ++negatives;
        };
        for (uint32_t n : {0u, 3u, 6u, 32u, UINT32_MAX}) {
            auto test = layout;
            test.count = n;
            reject(test);
        }
        for (uint32_t i = 0; i < layout.count; ++i) {
            for (auto field : {&Element::index, &Element::format, &Element::slot,
                               &Element::offset, &Element::step, &Element::kind}) {
                auto test = layout;
                ++(test.elements[i].*field);
                reject(test);
            }
            auto test = layout;
            test.names[i] = nullptr;
            reject(test);
            test.names[i] = "BLENDWEIGHT";
            reject(test);
        }
        layout.elements[layout.count - 2].format = 42; // R32_UINT
        reject(layout);
    }
    assert(targetMatches("Game.exe", "C:\\test\\GAME.exe"));
    assert(targetMatches("Some Game.exe", "/test/Some Game.exe"));
    assert(!targetMatches("Game.exe", "othergame.exe"));
    assert(!targetMatches("Game.exe", "C:\\Game.exe\\other.exe"));
    assert(!targetMatches("*.exe", "Game.exe"));
    assert(!targetMatches(nullptr, "game.exe"));
    printf("PASS layout and process filters (%d invalid layouts rejected)\n", negatives);
}
