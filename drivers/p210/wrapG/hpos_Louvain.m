function varargout = hpos_Louvain(varargin)
% P2-10 battery, G arm: same-name seeding wrapper: reseeds, then calls the original through its captured handle
[varargout{1:max(nargout, 1)}] = p210_call('hpos_Louvain', 'meas', p210_orig('hpos_Louvain'), nargout, varargin{:});
end
