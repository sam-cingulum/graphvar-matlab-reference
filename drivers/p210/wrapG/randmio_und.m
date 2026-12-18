function varargout = randmio_und(varargin)
% P2-10 battery, G arm: same-name seeding wrapper: reseeds, then calls the original through its captured handle
[varargout{1:max(nargout, 1)}] = p210_call('randmio_und', 'net', p210_orig('randmio_und'), nargout, varargin{:});
end
