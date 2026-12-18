function d = p210_dig(x)
% [numel, sum of the 16-bit halves mod 2^32, sum of half * (index mod 251)]: exact in binary64 for up to 10^6 words
x = double(x(:));
if isempty(x)
    d = [0 0 0];
    return
end
u = double(typecast(x, 'uint16'));
idx = mod((1:numel(u))', 251);
d = [numel(x), mod(sum(u), 2^32), sum(u .* idx)];
end
