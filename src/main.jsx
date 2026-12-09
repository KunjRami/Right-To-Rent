import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { MapContainer, TileLayer, Marker, Popup, useMap, Circle } from 'react-leaflet';
import L from 'leaflet';
import { Search, MapPin, SlidersHorizontal, Heart, BedDouble, Bath, Ruler, ShieldCheck, ChevronDown, LocateFixed, Plus, X, ArrowUpRight, Sparkles, Home, List, Map as MapIcon, Check, LoaderCircle, Building2, Wallet, Navigation, CircleHelp } from 'lucide-react';
import 'leaflet/dist/leaflet.css';
import './style.css';
import { api, getStoredUser, getToken, setSession, clearSession, normalizeProperty } from './api';

const iconFor = (price, active=false) => L.divIcon({ className: 'price-marker-wrap', html: `<div class="price-marker ${active?'active':''}">₹${Math.round(price/1000)}k</div>`, iconSize:[70,36], iconAnchor:[35,18] });
const photo = (id, w=900) => `https://images.unsplash.com/${id}?auto=format&fit=crop&w=${w}&q=82`;
const loadListings = () => [];


function AuthModal({onClose,onAuthenticated,notify}){
 const [mode,setMode]=useState('login'); const [role,setRole]=useState('tenant'); const [name,setName]=useState(''); const [email,setEmail]=useState(''); const [password,setPassword]=useState(''); const [phone,setPhone]=useState(''); const [busy,setBusy]=useState(false); const [error,setError]=useState('');
 const submit=async(e)=>{e.preventDefault();setBusy(true);setError('');try{const result=await api(mode==='login'?'/auth/login':'/auth/register',{method:'POST',body:JSON.stringify(mode==='login'?{email,password}:{name,email,password,phone,role})});setSession(result.accessToken,result.user);onAuthenticated(result.user);notify(`Welcome ${result.user.name}`);onClose();}catch(err){setError(err.message)}finally{setBusy(false)}};
 return <div className="modal-backdrop" onClick={onClose}><div className="add-modal auth-modal" onClick={e=>e.stopPropagation()}><div className="modal-header"><div><span className="eyebrow">RIGHTTORENT ACCOUNT</span><h2>{mode==='login'?'Welcome back':'Create your account'}</h2><p>{mode==='login'?'Sign in to save homes and contact owners.':'Join RightToRent to find or list a home.'}</p></div><button className="modal-close" onClick={onClose}><X size={18}/></button></div><form className="add-form" onSubmit={submit}>{mode==='register'&&<><label>Full name<input value={name} onChange={e=>setName(e.target.value)} required minLength={2}/></label><label>Account type<select value={role} onChange={e=>setRole(e.target.value)}><option value="tenant">Tenant / Home seeker</option><option value="owner">Property owner</option></select></label><label>Phone (optional)<input value={phone} onChange={e=>setPhone(e.target.value)}/></label></>}<label>Email<input type="email" value={email} onChange={e=>setEmail(e.target.value)} required/></label><label>Password<input type="password" value={password} onChange={e=>setPassword(e.target.value)} required minLength={mode==='register'?8:1} placeholder={mode==='register'?'At least 8 characters':''}/></label>{error&&<p className="search-error">{error}</p>}<button className="submit-listing" disabled={busy}>{busy?'Please wait…':mode==='login'?'Sign in':'Create account'}</button><p className="form-note">{mode==='login'?"Local admin: admin@righttorent.com / Admin@12345 · Local owner: demo.owner@righttorent.com / Owner@12345":'Use at least 8 characters for your password.'}</p><button type="button" className="text-link auth-switch" onClick={()=>{setMode(mode==='login'?'register':'login');setError('')}}>{mode==='login'?'New here? Create an account':'Already have an account? Sign in'}</button></form></div></div>
}


function DashboardModal({user,onClose,notify}){
 const [data,setData]=useState(null); const [busy,setBusy]=useState(true); const [error,setError]=useState('');
 const refresh=async()=>{setBusy(true);setError('');try{if(user.role==='admin'){const [stats,pending]=await Promise.all([api('/admin/stats'),api('/admin/pending-properties')]);setData({stats,pending});}else{const [mine,enquiries]=await Promise.all([api('/properties/mine'),api('/enquiries/owner')]);setData({mine:mine.items||[],enquiries});}}catch(e){setError(e.message)}finally{setBusy(false)}};
 useEffect(()=>{refresh()},[]);
 const moderate=async(id,decision)=>{try{await api(`/admin/properties/${id}/${decision}`,{method:'PATCH'});notify(decision==='approve'?'Listing approved':'Listing rejected');refresh()}catch(e){notify(e.message)}};
 return <div className="modal-backdrop" onClick={onClose}><div className="add-modal dashboard-modal" onClick={e=>e.stopPropagation()}><div className="modal-header"><div><span className="eyebrow">{user.role==='admin'?'ADMIN CONSOLE':'OWNER SPACE'}</span><h2>{user.role==='admin'?'Platform dashboard':'My listings'}</h2><p>{user.role==='admin'?'Review and moderate submitted rental listings.':'Track your listings and incoming enquiries.'}</p></div><button className="modal-close" onClick={onClose}><X size={18}/></button></div>{busy?<div className="dashboard-loading">Loading dashboard…</div>:error?<p className="search-error">{error}</p>:user.role==='admin'?<div className="dashboard-content"><div className="dashboard-stats">{Object.entries(data.stats).map(([k,v])=><div key={k}><small>{k.replace(/([A-Z])/g,' $1')}</small><strong>{v}</strong></div>)}</div><h3>Listings awaiting review ({data.pending.length})</h3>{data.pending.length?data.pending.map(item=><div className="dashboard-row" key={item.id}><div><strong>{item.title}</strong><small>{item.address?.locality}, {item.address?.city} · ₹{Number(item.rent).toLocaleString('en-IN')}/mo</small></div><div className="dashboard-actions"><button onClick={()=>moderate(item.id,'approve')}>Approve</button><button className="reject" onClick={()=>moderate(item.id,'reject')}>Reject</button></div></div>):<p className="dashboard-empty">No pending listings right now.</p>}</div>:<div className="dashboard-content"><h3>Your properties ({data.mine.length})</h3>{data.mine.length?data.mine.map(item=><div className="dashboard-row" key={item.id}><div><strong>{item.title}</strong><small>{item.locality}, {item.city} · ₹{Number(item.rent).toLocaleString('en-IN')}/mo</small></div><span className={`status-pill ${item.verificationStatus}`}>{item.verificationStatus||'pending'}</span></div>):<p className="dashboard-empty">No listings yet. Use “List your property” to submit your first one.</p>}<h3>Enquiries received ({data.enquiries.length})</h3>{data.enquiries.length?data.enquiries.map(q=><div className="dashboard-row" key={q.id}><div><strong>{q.tenantName}</strong><small>{q.message}</small></div><span className="status-pill">{q.status}</span></div>):<p className="dashboard-empty">No enquiries yet.</p>}</div>}</div></div>
}

function Recenter({center,zoom=13}) { const map=useMap(); useEffect(()=>{if(center) map.flyTo(center,zoom,{duration:0.8});},[center,zoom,map]); return null; }
function BoundsListener({setBounds}) { const map=useMap(); useEffect(()=>{const update=()=>{const b=map.getBounds(); setBounds({south:b.getSouth(),north:b.getNorth(),west:b.getWest(),east:b.getEast()});}; map.on('moveend',update); update(); return ()=>map.off('moveend',update);},[map,setBounds]); return null; }
const fmt = n => new Intl.NumberFormat('en-IN').format(Number(n || 0));
const cleanDescription = value => String(value || '').replace(/<br\s*\/?\s*>/gi, '\n').replace(/<[^>]*>/g, '').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').trim();
const getImageUrl = (image) => {
    if (!image) return '';

    if (typeof image === 'string') {
        return image;
    }

    return image.src || image.url || image.original || '';
};
function App(){
 const [listings,setListings]=useState(loadListings);
 const [user,setUser]=useState(getStoredUser);
 const [authOpen,setAuthOpen]=useState(false);
 const [dashboardOpen,setDashboardOpen]=useState(false);
 const [apiBusy,setApiBusy]=useState(true);
 const [apiError,setApiError]=useState('');
 const [favorites,setFavorites]=useState(()=>JSON.parse(localStorage.getItem('rtr-favorites')||'[]'));
 const [center,setCenter]=useState([23.027714,72.551412]);
 const [locationText,setLocationText]=useState('Ahmedabad, Gujarat');
 const [searchInput,setSearchInput]=useState('');
 const [listingKeyword,setListingKeyword]=useState('');
 const [detailImage,setDetailImage]=useState('');
 const [searching,setSearching]=useState(false);
 const [searchError,setSearchError]=useState('');
 const [bounds,setBounds]=useState(null);
 const [activeId,setActiveId]=useState(null);
 const [selected,setSelected]=useState(null);
 const [view,setView]=useState('map');
 const [showFilters,setShowFilters]=useState(false);
 const [filters,setFilters]=useState({maxRent:150000,minBeds:0,type:'Any',furnishing:'Any'});
 const [sort,setSort]=useState('recommended');
 const [radius,setRadius]=useState(12);
 const [addOpen,setAddOpen]=useState(false);
 const [toast,setToast]=useState('');
 const [draft,setDraft]=useState({title:'',locality:'',city:'Vadodara',rent:'',deposit:'',beds:'1',baths:'1',area:'',type:'Apartment',furnishing:'Unfurnished',lat:'',lng:'',description:''});
 const [locationBusy,setLocationBusy]=useState(false);
 const [areaSearch,setAreaSearch]=useState(false);
 useEffect(()=>{localStorage.setItem('rtr-favorites',JSON.stringify(favorites));},[favorites]);
 useEffect(()=>{let live=true; const load=async()=>{setApiBusy(true);setApiError('');try{let query=new URLSearchParams();if(!listingKeyword.trim()){if(areaSearch&&bounds){query.set('south',bounds.south);query.set('north',bounds.north);query.set('west',bounds.west);query.set('east',bounds.east);}else{query.set('lat',center[0]);query.set('lng',center[1]);query.set('radius_km',radius);}}query.set('max_rent',filters.maxRent);if(listingKeyword.trim())query.set('q',listingKeyword.trim());query.set('min_beds',filters.minBeds);if(filters.type!=='Any')query.set('property_type',filters.type);if(filters.furnishing!=='Any')query.set('furnishing',filters.furnishing);query.set('sort',sort);const result=await api(`/properties?${query.toString()}`);if(live)setListings((result.items||[]).map(normalizeProperty));}catch(err){
    console.error("RightToRent API Error:", err);

    if(live){
        setApiError(err.message || 'Unable to connect to the backend.');
        setListings([]);
    }
}finally{if(live)setApiBusy(false)}};load();return()=>{live=false}},[center,radius,areaSearch,areaSearch?bounds:null,filters.maxRent,filters.minBeds,filters.type,filters.furnishing,sort,listingKeyword]);
 useEffect(()=>{if(user&&getToken()){api('/favorites').then(r=>setFavorites(r.ids||[])).catch(()=>{})}},[user]);
 const nearbyListings=useMemo(()=>listingKeyword.trim()?listings:listings.filter(p=>{
   const distanceKm=L.latLng(center).distanceTo([p.lat,p.lng])/1000;
   return distanceKm<=radius;
 }),[listings,center,radius,listingKeyword]);
 const areaListings=useMemo(()=>listingKeyword.trim()?listings:areaSearch&&bounds?listings.filter(p=>p.lat>=bounds.south&&p.lat<=bounds.north&&p.lng>=bounds.west&&p.lng<=bounds.east):nearbyListings,[areaSearch,bounds,listings,nearbyListings,listingKeyword]);
 const filtered=useMemo(()=>areaListings.filter(p=>p.rent<=filters.maxRent && p.beds>=filters.minBeds && (filters.type==='Any'||p.type===filters.type) && (filters.furnishing==='Any'||p.furnishing===filters.furnishing)), [areaListings,filters]);
 const sorted=useMemo(()=>{let a=[...filtered]; if(sort==='price-low')a.sort((x,y)=>x.rent-y.rent); if(sort==='price-high')a.sort((x,y)=>y.rent-x.rent); if(sort==='newest')a.sort((x,y)=>x.posted==='Today'?-1:y.posted==='Today'?1:0); if(sort==='recommended')a.sort((x,y)=>(y.verified?1:0)-(x.verified?1:0)); return a;},[filtered,sort]);
 const toggleFav=async id=>{if(!user||!getToken()){setFavorites(prev=>prev.includes(id)?prev.filter(x=>x!==id):[...prev,id]);notify('Saved locally. Sign in to sync favorites across sessions.');return;}try{const result=await api(`/favorites/${id}`,{method:'POST'});setFavorites(prev=>result.favorited?[...new Set([...prev,id])]:prev.filter(x=>x!==id));}catch(e){notify(e.message)}};
 const notify=msg=>{setToast(msg);setTimeout(()=>setToast(''),2800);};
 const doSearch=async(query=searchInput)=>{if(!query.trim())return;setSearching(true);setSearchError('');try{const res=await fetch(`https://nominatim.openstreetmap.org/search?format=jsonv2&limit=1&q=${encodeURIComponent(query)}`);if(!res.ok)throw new Error('Location search is temporarily unavailable.');const data=await res.json();if(data.length){const found=data[0];const c=[Number(found.lat),Number(found.lon)];setCenter(c);setAreaSearch(false);setLocationText(found.display_name.split(',').slice(0,3).join(','));setListingKeyword('');setRadius(20);}else{setListingKeyword(query.trim());setAreaSearch(false);setView('list');setSearchError('');}setSearchInput('');setActiveId(null);}catch(e){setListingKeyword(query.trim());setView('list');setSearchError('Searching matching property names and localities instead.');}finally{setSearching(false);}};
 const useMyLocation=()=>{if(!navigator.geolocation){notify('Geolocation is not supported in this browser');return;}setLocationBusy(true);navigator.geolocation.getCurrentPosition(async pos=>{const c=[pos.coords.latitude,pos.coords.longitude];setCenter(c);setAreaSearch(false);setLocationText('Your current location');setLocationBusy(false);try{const r=await fetch(`https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${c[0]}&lon=${c[1]}`);const d=await r.json();if(d?.display_name)setLocationText(d.display_name.split(',').slice(0,3).join(','));}catch{}},err=>{setLocationBusy(false);notify(err.code===1?'Location permission denied':'Could not determine location');},{enableHighAccuracy:true,timeout:10000});};
 const saveListing=async()=>{if(!draft.title||!draft.rent||!draft.locality||!draft.lat||!draft.lng){notify('Please complete required fields and pin the location');return;}if(!user||user.role==='tenant'){notify('Sign in with an Owner account to submit a listing');setAddOpen(false);setAuthOpen(true);return;}try{const result=await api('/properties',{method:'POST',body:JSON.stringify({title:draft.title,description:draft.description,propertyType:draft.type,bedrooms:Number(draft.beds),bathrooms:Number(draft.baths),areaSqFt:Number(draft.area||0),rent:Number(draft.rent),deposit:Number(draft.deposit||0),furnishing:draft.furnishing,amenities:['New listing'],images:[photo('photo-1600607687939-ce8a6c25118c')],locality:draft.locality,city:draft.city,state:'Gujarat',latitude:Number(draft.lat),longitude:Number(draft.lng),availableFrom:'Available now'})});setAddOpen(false);setDraft({title:'',locality:'',city:'Vadodara',rent:'',deposit:'',beds:'1',baths:'1',area:'',type:'Apartment',furnishing:'Unfurnished',lat:'',lng:'',description:''});notify('Listing submitted. It will appear publicly after admin review.');}catch(e){notify(e.message)}};
const openListing = (p) => {
    setSelected(p);

    const images = (p.images || [])
        .map(getImageUrl)
        .filter(Boolean);

    setDetailImage(images[0] || p.image || '');

    setActiveId(p.id);
};
 //  const openListing=p=>{setSelected(p);setDetailImage(p.images?.[0] || p.image || '');setActiveId(p.id);};
 const pickOnMap=()=>{notify('Tip: enter latitude and longitude, or use current location to set a pin.');};
 return <div className="app-shell">
  <header className="topbar"><a className="brand" href="#"><span className="brand-icon"><Home size={20}/></span><span>Right<span className="brand-accent">To</span>Rent</span></a><div className="top-links"><button className="text-link" onClick={()=>setView('list')}>Explore rentals</button><button className="text-link" onClick={()=>user?.role==='owner'||user?.role==='admin'?setAddOpen(true):setAuthOpen(true)}>List your property</button>{user&&<button className="text-link" onClick={()=>setDashboardOpen(true)}>{user.role==='admin'?'Admin':'My dashboard'}</button>}</div><button className="profile-chip" onClick={()=>user? (clearSession(),setUser(null),setFavorites([]),notify('Signed out')):setAuthOpen(true)}><span className="avatar">{user?.name?.[0]||'G'}</span><span>{user?.name?.split(' ')[0]||'Sign in'}</span><ChevronDown size={15}/></button></header>
  <section className="hero-strip"><div><span className="eyebrow"><Sparkles size={13}/> RENTAL DISCOVERY, REIMAGINED</span><h1>Find a place that feels <em>right.</em></h1><p>Explore homes around the neighbourhoods you love.</p></div><div className="hero-art"><div className="hero-house"><Home size={28}/></div><span className="art-pin pin-one">Rent</span><span className="art-pin pin-two">Homes</span><span className="art-pin pin-three">Nearby</span></div></section>
  <main className="workspace">
   <section className="search-panel"><div className="location-search"><MapPin size={18}/><div className="search-field"><label>Search location or property</label><input value={searchInput} onChange={e=>setSearchInput(e.target.value)} onKeyDown={e=>e.key==='Enter'&&doSearch()} placeholder={locationText||'Locality, landmark or property title'}/></div><button className="search-btn" onClick={()=>doSearch()} disabled={searching}>{searching?<LoaderCircle size={17} className="spin"/>:<Search size={17}/>}<span>Search</span></button></div><button className="locate-btn" onClick={useMyLocation} disabled={locationBusy}><LocateFixed size={17}/>{locationBusy?'Locating…':'Use my location'}</button></section>
   {searchError&&<div className="search-error">{searchError}</div>}
   <div className="search-meta"><div><span className="current-location"><MapPin size={14}/>{locationText}</span><span className="result-count">{sorted.length} homes nearby</span></div><div className="meta-controls"><button className={`filter-toggle ${showFilters?'on':''}`} onClick={()=>setShowFilters(!showFilters)}><SlidersHorizontal size={15}/> Filters <span className="filter-dot"/></button><select className="sort-select" value={sort} onChange={e=>setSort(e.target.value)}><option value="recommended">Recommended</option><option value="price-low">Rent: low to high</option><option value="price-high">Rent: high to low</option><option value="newest">Newest</option></select><div className="view-switch"><button onClick={()=>setView('map')} className={view==='map'?'selected':''}><MapIcon size={15}/></button><button onClick={()=>setView('list')} className={view==='list'?'selected':''}><List size={15}/></button></div></div></div>
   {showFilters&&<div className="filters-box"><div className="filter-item"><label>Maximum rent <strong>₹{fmt(filters.maxRent)}</strong></label><input type="range" min="5000" max="250000" step="5000" value={filters.maxRent} onChange={e=>setFilters({...filters,maxRent:Number(e.target.value)})}/></div><div className="filter-item"><label>Bedrooms</label><select value={filters.minBeds} onChange={e=>setFilters({...filters,minBeds:Number(e.target.value)})}><option value="0">Any</option><option value="1">1+ BHK</option><option value="2">2+ BHK</option><option value="3">3+ BHK</option></select></div><div className="filter-item"><label>Property type</label><select value={filters.type} onChange={e=>setFilters({...filters,type:e.target.value})}><option>Any</option><option>Apartment</option><option>Studio</option><option>Independent House</option></select></div><div className="filter-item"><label>Furnishing</label><select value={filters.furnishing} onChange={e=>setFilters({...filters,furnishing:e.target.value})}><option>Any</option><option>Fully Furnished</option><option>Semi Furnished</option><option>Semi-furnished</option><option>Furnished</option><option>Unfurnished</option><option>Not specified</option></select></div><button className="reset-filters" onClick={()=>setFilters({maxRent:150000,minBeds:0,type:'Any',furnishing:'Any'})}>Reset</button></div>}
   <div className={`results-layout ${view==='list'?'list-only':''}`}>
    {view==='map'&&<div className="map-panel"><MapContainer center={center} zoom={13} scrollWheelZoom className="leaflet-map"><TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"/><Recenter center={center}/><BoundsListener setBounds={setBounds}/><Circle center={center} radius={radius*1000} pathOptions={{color:'#327a62',fillColor:'#61bd92',fillOpacity:.035,weight:1,dashArray:'5 7'}}/>{sorted.filter(p=>p.lat&&p.lng).map(p=><Marker key={p.id} position={[p.lat,p.lng]} icon={iconFor(p.rent,p.id===activeId)} eventHandlers={{click:()=>openListing(p)}}><Popup><b>{p.title}</b><br/>₹{fmt(p.rent)}/month</Popup></Marker>)}</MapContainer><div className="map-radius"><label>Search radius</label><select value={radius} onChange={e=>setRadius(Number(e.target.value))}><option value="3">3 km</option><option value="5">5 km</option><option value="8">8 km</option><option value="12">12 km</option><option value="20">20 km</option><option value="35">35 km</option></select></div><button className="map-area-btn" onClick={()=>{setAreaSearch(true);notify(`Searching visible map area`);}}><Search size={15}/> Search this area</button><div className="map-legend"><span className="legend-dot"/> Rental price markers <span className="legend-note">· database listings</span></div></div>}
    <div className="listing-column"><div className="list-heading"><div><h2>Homes to explore</h2><p>Live rental listings matching your search</p></div><span className="demo-badge">{apiBusy?'LOADING…':'DATABASE LISTINGS'}</span></div><div className="listing-scroll">{sorted.length?sorted.map(p=><article className={`property-card ${activeId===p.id?'active-card':''}`} key={p.id} onMouseEnter={()=>setActiveId(p.id)}><div className="property-image" onClick={()=>openListing(p)}>{p.image?<img src={p.image} alt={p.title} loading="lazy"/>:<div className="image-placeholder"><Building2 size={34}/></div>}<span className="image-label">{p.type}</span><button className={`favorite-btn ${favorites.includes(p.id)?'favorited':''}`} onClick={e=>{e.stopPropagation();toggleFav(p.id)}}><Heart size={17} fill={favorites.includes(p.id)?'currentColor':'none'}/></button></div><div className="property-body"><div className="property-title-row"><h3 onClick={()=>openListing(p)}>{p.title}</h3>{p.verified&&<span className="verified" title="Verified listing"><ShieldCheck size={14}/></span>}</div><p className="property-locality"><MapPin size={13}/>{p.locality}, {p.city}</p><div className="property-specs"><span><BedDouble size={14}/>{p.beds} BHK</span>{p.baths>0&&<span><Bath size={14}/>{p.baths} bath</span>}{p.area>0&&<span><Ruler size={14}/>{fmt(p.area)} sq ft</span>}</div><div className="property-bottom"><div><strong>₹{fmt(p.rent)}</strong><span>/month</span></div><button className="view-details" onClick={()=>openListing(p)}>Details <ArrowUpRight size={14}/></button></div></div></article>):<div className="empty-state"><div className="empty-icon"><MapPin size={24}/></div><h3>No rentals found here yet</h3><p>Try widening your search radius or adjusting your filters.</p><button onClick={()=>{setRadius(35);setFilters({maxRent:60000,minBeds:0,type:'Any',furnishing:'Any'});}}>Expand search</button></div>}</div></div>
   </div>
   <footer className="app-footer"><span><ShieldCheck size={14}/> Built for easier home discovery</span><span>Map data © OpenStreetMap · Rental details depend on listing availability</span></footer>
  </main>
  {selected&&<div className="modal-backdrop" onClick={()=>setSelected(null)}><div className="detail-modal" onClick={e=>e.stopPropagation()}><button className="modal-close" onClick={()=>setSelected(null)}><X size={19}/></button>
   <div className="detail-gallery">

    <img
        className="detail-cover"
        src={detailImage || selected.image}
        alt={selected.title}
    />

    {selected.images?.length > 0 && (
        <div className="detail-thumbnails">

            {selected.images
                .map(getImageUrl)
                .filter(Boolean)
                .slice(0, 12)
                .map((src, i) => (

                    <button
                        key={`${src}-${i}`}
                        className={
                            detailImage === src ? 'active-thumb' : ''
                        }
                        onClick={() => setDetailImage(src)}
                    >
                        <img
                            src={src}
                            alt={`Property view ${i + 1}`}
                            loading="lazy"
                        />
                    </button>

                ))}

        </div>
    )}

</div>
   {/* <div className="detail-gallery"><img className="detail-cover" src={detailImage||selected.image} alt={selected.title}/>{selected.images?.length>1&&<div className="detail-thumbnails">{selected.images.slice(0,12).map((src,i)=><button key={`${src}-${i}`} className={detailImage===src?'active-thumb':''} onClick={()=>setDetailImage(src)}><img src={src} alt={`Property view ${i+1}`} loading="lazy"/></button>)}</div>}</div> */}
   <div className="detail-content"><div className="detail-topline"><span className="detail-type">{selected.type} · {selected.furnishing}</span>{selected.verified&&<span className="verified-pill"><ShieldCheck size={14}/> Verified listing</span>}</div>
    <h2>{selected.title}</h2><p className="property-locality"><MapPin size={14}/>{selected.address}</p>
    <div className="detail-price">₹{fmt(selected.rent)} <small>/ month</small></div>
    <div className="detail-stats">{selected.beds>0&&<span><BedDouble/>{selected.beds} bedrooms</span>}{selected.baths>0&&<span><Bath/>{selected.baths} bathrooms</span>}{selected.area>0&&<span><Ruler/>{fmt(selected.area)} sq ft</span>}</div>
    <div className="detail-pricing"><div><small>Security deposit</small><strong>{selected.deposit?`₹${fmt(selected.deposit)}`:'Not specified'}</strong></div><div><small>Maintenance</small><strong>{selected.maintenance?`₹${fmt(selected.maintenance)}`:'Not specified'}</strong></div><div><small>Brokerage</small><strong>{selected.brokerage?`₹${fmt(selected.brokerage)}`:'Not specified'}</strong></div></div>
    <h4>Property details</h4><div className="detail-facts">{selected.floor&&<div><small>Floor</small><strong>{selected.floor}</strong></div>}{selected.carpetArea&&<div><small>Carpet area</small><strong>{selected.carpetArea}</strong></div>}{selected.builtUpArea&&<div><small>Built-up area</small><strong>{selected.builtUpArea}</strong></div>}{selected.propertyAge&&<div><small>Property age</small><strong>{selected.propertyAge}</strong></div>}{selected.facing&&<div><small>Facing</small><strong>{selected.facing}</strong></div>}{selected.balcony&&<div><small>Balcony</small><strong>{selected.balcony}</strong></div>}{selected.leaseType&&<div><small>Lease type</small><strong>{selected.leaseType}</strong></div>}{selected.priceNegotiable&&<div><small>Price negotiable</small><strong>{selected.priceNegotiable}</strong></div>}{selected.parking&&<div><small>Parking</small><strong>{selected.parking}</strong></div>}{selected.available&&<div><small>Availability</small><strong>{selected.available}</strong></div>}</div>
    {selected.description&&<><h4>About this home</h4><p className="detail-description">{cleanDescription(selected.description)}</p></>}
    {(selected.amenities?.length>0||selected.highlights?.length>0)&&<><h4>Amenities & highlights</h4><div className="amenity-tags">{[...new Set([...(selected.amenities||[]),...(selected.highlights||[]),...(selected.flatAmenities||[]).map(a=>a.count?`${a.label} ×${a.count}`:a.label),...(selected.societyAmenities||[]).map(a=>a.label)])].map(a=><span key={a}>{a}</span>)}</div></>}
    <div className="owner-card"><div className="owner-avatar">{(selected.owner||'P')[0]}</div><div><strong>{selected.owner||'Property contact'}</strong><small>{selected.isScraped?'Listing contact':'Property owner'} · {selected.posted?String(selected.posted).slice(0,10):'Listed property'}</small></div><button onClick={async()=>{if(!user){setSelected(null);setAuthOpen(true);return;}try{await api('/enquiries',{method:'POST',body:JSON.stringify({propertyId:selected.id,message:'Hi, I am interested in this rental property. Could you please share more details and availability?'})});notify('Your enquiry has been submitted');}catch(e){notify(e.message)}}} className="contact-btn">Send enquiry</button></div>
   </div></div></div>}
  {addOpen&&<div className="modal-backdrop" onClick={()=>setAddOpen(false)}><div className="add-modal" onClick={e=>e.stopPropagation()}><div className="modal-header"><div><span className="eyebrow">OWNER TOOLS</span><h2>List your property</h2><p>Publish a rental listing to the marketplace.</p></div><button className="modal-close" onClick={()=>setAddOpen(false)}><X size={18}/></button></div><div className="add-form"><label>Listing title *<input value={draft.title} onChange={e=>setDraft({...draft,title:e.target.value})} placeholder="e.g. Bright 2 BHK near the park"/></label><div className="form-row"><label>Locality *<input value={draft.locality} onChange={e=>setDraft({...draft,locality:e.target.value})} placeholder="Area / locality"/></label><label>City<input value={draft.city} onChange={e=>setDraft({...draft,city:e.target.value})}/></label></div><div className="form-row"><label>Monthly rent *<input type="number" value={draft.rent} onChange={e=>setDraft({...draft,rent:e.target.value})} placeholder="₹"/></label><label>Deposit<input type="number" value={draft.deposit} onChange={e=>setDraft({...draft,deposit:e.target.value})} placeholder="₹"/></label></div><div className="form-row three"><label>BHK<select value={draft.beds} onChange={e=>setDraft({...draft,beds:e.target.value})}><option>1</option><option>2</option><option>3</option><option>4</option></select></label><label>Bathrooms<select value={draft.baths} onChange={e=>setDraft({...draft,baths:e.target.value})}><option>1</option><option>2</option><option>3</option></select></label><label>Area sq ft<input type="number" value={draft.area} onChange={e=>setDraft({...draft,area:e.target.value})} placeholder="e.g. 850"/></label></div><div className="form-row"><label>Property type<select value={draft.type} onChange={e=>setDraft({...draft,type:e.target.value})}><option>Apartment</option><option>Studio</option><option>Independent House</option></select></label><label>Furnishing<select value={draft.furnishing} onChange={e=>setDraft({...draft,furnishing:e.target.value})}><option>Unfurnished</option><option>Semi-furnished</option><option>Furnished</option></select></label></div><div className="form-row"><label>Latitude *<input value={draft.lat} onChange={e=>setDraft({...draft,lat:e.target.value})} placeholder="22.3072"/></label><label>Longitude *<input value={draft.lng} onChange={e=>setDraft({...draft,lng:e.target.value})} placeholder="73.1812"/></label></div><button className="secondary-location" onClick={()=>{if(!navigator.geolocation){notify('Location not supported');return;}navigator.geolocation.getCurrentPosition(pos=>setDraft({...draft,lat:String(pos.coords.latitude),lng:String(pos.coords.longitude)}),()=>notify('Could not get your location'));}}><LocateFixed size={15}/> Use current coordinates</button><label>Description<textarea rows="3" value={draft.description} onChange={e=>setDraft({...draft,description:e.target.value})} placeholder="Describe the property and neighbourhood"/></label><p className="form-note">* Required fields. Listing is stored in MongoDB and queued for admin review.</p><button className="submit-listing" onClick={saveListing}><Plus size={17}/> Submit listing</button></div></div></div>}
  {authOpen && (
    <AuthModal
        onClose={() => setAuthOpen(false)}
        onAuthenticated={(loggedInUser) => setUser(loggedInUser)}
        notify={notify}
    />
)}

{dashboardOpen && user && (
    <DashboardModal
        user={user}
        onClose={() => setDashboardOpen(false)}
        notify={notify}
    />
)}
  {apiError && (
  <div className="backend-banner">
    {apiError}
    <span>
      API: {import.meta.env.VITE_API_URL || 'http://localhost:8000'}/docs
    </span>
  </div>
)}
 </div>
}

createRoot(document.getElementById('root')).render(<App/>);
