#version 440

// Soft shadow of a rounded rectangle. The item is larger than the rectangle by `blur` on every side.

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float radius;   // corner radius of the rectangle
    float blur;     // width of the soft edge
    vec2 size;      // item size
    vec4 tint;      // colour of the shadow (premultiplied)
};

void main()
{
    vec2 point = (qt_TexCoord0 - 0.5) * size;
    vec2 corner = abs(point) - (size * 0.5 - blur) + radius;
    float outside = length(max(corner, 0.0)) + min(max(corner.x, corner.y), 0.0) - radius;
    float strength = 1.0 - smoothstep(-blur, blur, outside);
    fragColor = tint * (strength * qt_Opacity);
}
