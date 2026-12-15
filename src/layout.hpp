#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <strings.h>

namespace stagein {

// Observed x86_64 ABI of D3DMetal 4 beta 4. Never inspect other versions.
struct Element {
    uint32_t index, format, slot, offset, step, kind;
};
struct Layout {
    const char *names[31];
    Element elements[31];
    uint32_t count;
};
static_assert(sizeof(Element) == 24);
static_assert(offsetof(Layout, elements) == 0xf8);
static_assert(offsetof(Layout, count) == 0x3e0 && sizeof(Layout) == 0x3e8);

enum class Variant { Unknown, Full, Compact, Padded };

inline bool targetMatches(const char *target, const char *image) {
    if (!target || !image || !*target || strpbrk(target, "/\\*?")) return false;
    const size_t n = strlen(target);
    if (n <= 4 || strcasecmp(target + n - 4, ".exe")) return false;
    const char *name = image;
    for (; *image; ++image)
        if (*image == '/' || *image == '\\') name = image + 1;
    return !strcasecmp(name, target);
}

inline bool element(const Layout &l, size_t i, const char *name, unsigned format, unsigned offset) {
    const Element &e = l.elements[i];
    return l.names[i] && !strcasecmp(l.names[i], name) && e.index == 0 &&
           e.format == format && e.slot == 0 && e.offset == offset && e.step == 0 && e.kind == 0;
}

// Fast prefilter. Require the entire ordered input layout including the UV format.
// DXGI: 6 = R32G32B32_FLOAT, 30 = R8G8B8A8_UINT, 34 = R16G16_FLOAT.
inline Variant classify(const Layout &l) {
    if (l.count != 4 && l.count != 5) return Variant::Unknown;
    if (!element(l, 0, "POSITION", 6, 0) || !element(l, 1, "NORMAL", 6, 12))
        return Variant::Unknown;
    if (l.count == 5) {
        if (element(l, 2, "TANGENT", 6, 24) && element(l, 3, "BLENDINDICES", 30, 36)
            && element(l, 4, "TEXCOORD", 34, 40)) return Variant::Full;
    } else {
        if (element(l, 2, "BLENDINDICES", 30, 24) && element(l, 3, "TEXCOORD", 34, 28))
            return Variant::Compact;
        if (element(l, 2, "BLENDINDICES", 30, 36) && element(l, 3, "TEXCOORD", 34, 40))
            return Variant::Padded;
    }
    return Variant::Unknown;
}

// The pinned converter emits compact, canonical JSON. Match complete arrays.
// Any serializer or signature change must fall through to the original function.
#define INPUT(name_, width_) "{\"columnCount\":" #width_ ",\"elementType\":\"Float\",\"index\":0,\"name\":\"" #name_ "0\"}"
inline constexpr char withTangent[] = "\"vertex_inputs\":[" INPUT(position,3) "," INPUT(normal,3) ","
    INPUT(tangent,3) "," INPUT(blendindices,1) "," INPUT(texcoord,2) "]";
inline constexpr char withoutTangent[] = "\"vertex_inputs\":[" INPUT(position,3) "," INPUT(normal,3) ","
    INPUT(blendindices,1) "," INPUT(texcoord,2) "]";
#undef INPUT

inline Variant match(Variant layout, const char *json) {
    if (!json || layout == Variant::Unknown || !strstr(json, "\"ShaderType\":\"Vertex\"") ||
        !strstr(json, "\"instance_id_index\":2,") || !strstr(json, "\"vertex_id_index\":1,") ||
        !strstr(json, "\"needs_draw_params\":false,")) return Variant::Unknown;
    if (layout == Variant::Full && strstr(json, withTangent)) return Variant::Full;
    if (strstr(json, withoutTangent))
        return layout == Variant::Compact ? Variant::Compact : Variant::Padded;
    return Variant::Unknown;
}

} // namespace stagein
