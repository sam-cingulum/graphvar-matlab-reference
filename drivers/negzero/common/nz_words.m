function w = nz_words(x)
% negative-zero battery: the binary64 words of a numeric array, column-major, as 16-digit hex strings (num2hex keeps the sign of a zero)
x = double(x(:));
if isempty(x)
    w = {};
else
    w = cellstr(num2hex(x))';
end
end
