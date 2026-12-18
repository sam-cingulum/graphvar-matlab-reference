function varargout = modularity_louvain_QOut_und(varargin)
% P2-10 battery, G arm: same-name seeding wrapper: reseeds, then calls the original through its captured handle
[varargout{1:max(nargout, 1)}] = p210_call('modularity_louvain_QOut_und', 'meas', p210_orig('modularity_louvain_QOut_und'), nargout, varargin{:});
end
