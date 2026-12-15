// A synthetic D3D11 draw. No game shader or other asset is needed.
#define COBJMACROS
#include <windows.h>
#include <d3d11.h>
#include <d3dcompiler.h>
#include <stdio.h>
#include <string.h>

#define CHECK(expr) do { \
    HRESULT result = (expr); \
    if (FAILED(result)) { \
        fprintf(stderr, "%s failed: %08lx\n", #expr, (unsigned long)result); \
        return 1; \
    } \
} while (0)

static ID3DBlob *compile(const char *hlsl, const char *profile) {
    ID3DBlob *code = NULL, *messages = NULL;
    HRESULT hr = D3DCompile(hlsl, strlen(hlsl), NULL, NULL, NULL, "main", profile,
                            D3DCOMPILE_ENABLE_STRICTNESS, 0, &code, &messages);
    if (messages) {
        fwrite(ID3D10Blob_GetBufferPointer(messages), 1, ID3D10Blob_GetBufferSize(messages), stderr);
        ID3D10Blob_Release(messages);
    }
    return FAILED(hr) ? NULL : code;
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    int compact = !strcmp(argv[1], "compact");
    int tangent = !strcmp(argv[1], "full");
    int control = !strcmp(argv[1], "control");
    if (!compact && !tangent && !control && strcmp(argv[1], "padded")) return 2;
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
    const char *vs = tangent
        ? "float4 main(float3 p:POSITION, float3 n:NORMAL, float3 t:TANGENT,"
          "float b:BLENDINDICES, float2 uv:TEXCOORD):SV_Position {"
          "return float4(p + n + t + float3(uv,b),1);}"
        : "float4 main(float3 p:POSITION, float3 n:NORMAL, float b:BLENDINDICES,"
          "float2 uv:TEXCOORD):SV_Position {return float4(p + n + float3(uv,b),1);}";
    const char *ps = "float4 main():SV_Target {return float4(0,1,0,1);}";
    ID3DBlob *vertex = compile(vs, "vs_5_0"), *pixel = compile(ps, "ps_5_0");
    if (!vertex || !pixel) return 3;

    ID3D11Device *device;
    ID3D11DeviceContext *ctx;
    CHECK(D3D11CreateDevice(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, 0, NULL, 0,
                            D3D11_SDK_VERSION, &device, NULL, &ctx));
    UINT blend = compact ? 24 : 36, stride = blend + 8, zero = 0;
    D3D11_INPUT_ELEMENT_DESC inputs[] = {
        {"POSITION", 0, DXGI_FORMAT_R32G32B32_FLOAT, 0, 0, 0, 0},
        {"NORMAL", 0, DXGI_FORMAT_R32G32B32_FLOAT, 0, 12, 0, 0},
        {"TANGENT", 0, DXGI_FORMAT_R32G32B32_FLOAT, 0, 24, 0, 0},
        {"BLENDINDICES", 0, control ? DXGI_FORMAT_R32_UINT : DXGI_FORMAT_R8G8B8A8_UINT,
         0, blend, 0, 0},
        {"TEXCOORD", 0, DXGI_FORMAT_R16G16_FLOAT, 0, blend + 4, 0, 0}
    };
    if (!tangent) { inputs[2] = inputs[3]; inputs[3] = inputs[4]; }
    void *data = ID3D10Blob_GetBufferPointer(vertex);
    SIZE_T len = ID3D10Blob_GetBufferSize(vertex);
    ID3D11VertexShader *vertexShader;
    ID3D11PixelShader *pixelShader;
    ID3D11InputLayout *layout;
    CHECK(ID3D11Device_CreateVertexShader(device, data, len, NULL, &vertexShader));
    CHECK(ID3D11Device_CreateInputLayout(device, inputs, tangent ? 5 : 4, data, len, &layout));
    CHECK(ID3D11Device_CreatePixelShader(device, ID3D10Blob_GetBufferPointer(pixel),
                                         ID3D10Blob_GetBufferSize(pixel), NULL, &pixelShader));

    float vertices[33] = {0};
    vertices[0] = vertices[1] = -1;
    vertices[stride / 4] = 1;
    vertices[stride / 4 + 1] = -1;
    vertices[stride / 2 + 1] = 1;
    D3D11_BUFFER_DESC bd = {.ByteWidth = 3 * stride, .Usage = D3D11_USAGE_IMMUTABLE,
                             .BindFlags = D3D11_BIND_VERTEX_BUFFER};
    D3D11_SUBRESOURCE_DATA initial = {.pSysMem = vertices};
    ID3D11Buffer *vb;
    CHECK(ID3D11Device_CreateBuffer(device, &bd, &initial, &vb));
    ID3D11Texture2D *target, *copy;
    ID3D11RenderTargetView *view;
    D3D11_TEXTURE2D_DESC td = {.Width = 64, .Height = 64, .MipLevels = 1, .ArraySize = 1,
        .Format = DXGI_FORMAT_R8G8B8A8_UNORM, .SampleDesc = {1, 0}, .BindFlags = D3D11_BIND_RENDER_TARGET};
    CHECK(ID3D11Device_CreateTexture2D(device, &td, NULL, &target));
    CHECK(ID3D11Device_CreateRenderTargetView(device, (ID3D11Resource *)target, NULL, &view));
    td.Usage = D3D11_USAGE_STAGING;
    td.BindFlags = 0;
    td.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    CHECK(ID3D11Device_CreateTexture2D(device, &td, NULL, &copy));
    D3D11_VIEWPORT viewport = {0, 0, 64, 64, 0, 1};
    D3D11_RASTERIZER_DESC rd = {.FillMode = D3D11_FILL_SOLID, .CullMode = D3D11_CULL_NONE};
    ID3D11RasterizerState *raster;
    CHECK(ID3D11Device_CreateRasterizerState(device, &rd, &raster));
    ID3D11DeviceContext_RSSetState(ctx, raster);
    ID3D11DeviceContext_RSSetViewports(ctx, 1, &viewport);
    ID3D11DeviceContext_IASetInputLayout(ctx, layout);
    ID3D11DeviceContext_IASetVertexBuffers(ctx, 0, 1, &vb, &stride, &zero);
    ID3D11DeviceContext_IASetPrimitiveTopology(ctx, D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    ID3D11DeviceContext_VSSetShader(ctx, vertexShader, NULL, 0);
    ID3D11DeviceContext_PSSetShader(ctx, pixelShader, NULL, 0);
    ID3D11DeviceContext_OMSetRenderTargets(ctx, 1, &view, NULL);
    float red[4] = {1, 0, 0, 1};
    ID3D11DeviceContext_ClearRenderTargetView(ctx, view, red);
    ID3D11DeviceContext_Draw(ctx, 3, 0);
    ID3D11DeviceContext_CopyResource(ctx, (ID3D11Resource *)copy, (ID3D11Resource *)target);
    ID3D11DeviceContext_Flush(ctx);
    D3D11_MAPPED_SUBRESOURCE mapped;
    CHECK(ID3D11DeviceContext_Map(ctx, (ID3D11Resource *)copy, 0, D3D11_MAP_READ, 0, &mapped));
    unsigned green = 0, background = 0;
    for (UINT y = 0; y < 64; ++y) {
        for (UINT x = 0; x < 64; ++x) {
            const BYTE *p = (const BYTE *)mapped.pData + y * mapped.RowPitch + x * 4;
            if (!p[0] && p[1] == 255 && !p[2] && p[3] == 255) ++green;
            if (p[0] == 255 && !p[1] && !p[2] && p[3] == 255) ++background;
        }
    }
    ID3D11DeviceContext_Unmap(ctx, (ID3D11Resource *)copy, 0);
    CHECK(ID3D11Device_GetDeviceRemovedReason(device));
    printf("%s: %u green pixels, %u background pixels\n", argv[1], green, background);
    return green == 2048 && background == 2048 ? 0 : 4;
}
