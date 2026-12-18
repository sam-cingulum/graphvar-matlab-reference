function varargout = hneg_Newman(varargin)
% P2-10 battery, G arm: same-name seeding wrapper: reseeds, then calls the original through its captured handle
[varargout{1:max(nargout, 1)}] = p210_call('hneg_Newman', 'meas', p210_orig('hneg_Newman'), nargout, varargin{:});
end
