#include <metal_stdlib>
using namespace metal;

// D3DMetal 4.0b4 dynamic vertex fetch contract. Buffer 0 is per-vertex.
struct vertexBufferAndLength {
    constant uchar *data;
    uint length;
    uint stride;
};
struct stageInResultStruct {
    float3 position;
    float3 normal;
#if TANGENT
    float3 tangent;
#endif
    float blendindices;
    float2 texcoord;
};

[[visible]] stageInResultStruct irconverter_stage_in_shader(
    constant vertexBufferAndLength *buffers, uint vertex_id, uint, uint)
{
    stageInResultStruct v = {};
    const uint stride = buffers[0].stride;
    const uint size = buffers[0].length;
    constexpr uint width = BLEND_OFFSET + 8;
    if (size < width || (stride && vertex_id > (size - width) / stride)) return v;
    constant uchar *base = buffers[0].data + stride * vertex_id;
    v.position = float3(*reinterpret_cast<constant packed_float3 *>(base));
    v.normal = float3(*reinterpret_cast<constant packed_float3 *>(base + 12));
#if TANGENT
    v.tangent = float3(*reinterpret_cast<constant packed_float3 *>(base + 24));
#endif
    // The DXBC signature takes one float, but expects the bits of a zero-extended uint.
    v.blendindices = as_type<float>(uint(base[BLEND_OFFSET]));
    v.texcoord = float2(*reinterpret_cast<constant half2 *>(base + BLEND_OFFSET + 4));
    return v;
}
