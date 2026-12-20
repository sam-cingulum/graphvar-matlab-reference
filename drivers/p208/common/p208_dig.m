function d = p208_dig(x)
% [numel, sum u, sum u .* mod(i, 251), sum u .* mod(i, 65521)] over u = the 16-bit halves of the binary64 words (little-endian halves, 1-based
% index i over the column-major words). Exact in binary64 for up to 10^5 words. A matrix's key in the eigen table.
x = double(x(:));
if isempty(x)
    d = [0 0 0 0];
    return
end
u = double(typecast(x, 'uint16'));
idx = (1:numel(u))';
d = [numel(x), sum(u), sum(u .* mod(idx, 251)), sum(u .* mod(idx, 65521))];
end
