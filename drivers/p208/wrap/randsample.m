function varargout = randsample(varargin)
% P2-08 battery: same-name seeding wrapper (kind 'unit'): sets or logs the stream, then calls the original through its captured handle
global P208O
[varargout{1:max(nargout, 1)}] = p208_call('randsample', 'unit', P208O.randsample, nargout, varargin{:});
end
