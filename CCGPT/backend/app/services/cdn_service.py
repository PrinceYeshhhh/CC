"""
CDN Integration Service
Enterprise-grade content delivery network integration
"""

import asyncio
import logging
from typing import Dict, Any, Optional, Union, List, Tuple
from dataclasses import dataclass, asdict
from enum import Enum
import json
import uuid
import time
from datetime import datetime, timedelta
import structlog
import hashlib
import mimetypes
import os
from pathlib import Path

import aiohttp
import aiofiles
from app.core.config import settings
from app.services.redis_cluster import get_redis_cluster
from app.services.audit_logger import get_audit_logger

logger = structlog.get_logger()


class CDNProvider(Enum):
    """CDN providers"""
    CLOUDFLARE = "cloudflare"
    AWS_CLOUDFRONT = "aws_cloudfront"
    AZURE_CDN = "azure_cdn"
    GOOGLE_CLOUD_CDN = "google_cloud_cdn"
    CUSTOM = "custom"


class AssetType(Enum):
    """Asset types"""
    IMAGE = "image"
    CSS = "css"
    JAVASCRIPT = "javascript"
    FONT = "font"
    DOCUMENT = "document"
    VIDEO = "video"
    AUDIO = "audio"
    OTHER = "other"


@dataclass
class CDNConfig:
    """CDN configuration"""
    provider: CDNProvider
    enabled: bool
    base_url: str
    api_key: str
    api_secret: str
    zone_id: Optional[str] = None
    cache_ttl: int = 3600  # 1 hour
    compression_enabled: bool = True
    minification_enabled: bool = True
    custom_headers: Dict[str, str] = None
    
    def __post_init__(self):
        if self.custom_headers is None:
            self.custom_headers = {}


@dataclass
class Asset:
    """Asset definition"""
    asset_id: str
    filename: str
    original_path: str
    cdn_url: str
    asset_type: AssetType
    size: int
    mime_type: str
    hash: str
    uploaded_at: datetime
    last_accessed: Optional[datetime] = None
    access_count: int = 0
    is_optimized: bool = False
    optimization_level: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'asset_id': self.asset_id,
            'filename': self.filename,
            'original_path': self.original_path,
            'cdn_url': self.cdn_url,
            'asset_type': self.asset_type.value,
            'size': self.size,
            'mime_type': self.mime_type,
            'hash': self.hash,
            'uploaded_at': self.uploaded_at.isoformat(),
            'last_accessed': self.last_accessed.isoformat() if self.last_accessed else None,
            'access_count': self.access_count,
            'is_optimized': self.is_optimized,
            'optimization_level': self.optimization_level
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Asset':
        return cls(
            asset_id=data['asset_id'],
            filename=data['filename'],
            original_path=data['original_path'],
            cdn_url=data['cdn_url'],
            asset_type=AssetType(data['asset_type']),
            size=data['size'],
            mime_type=data['mime_type'],
            hash=data['hash'],
            uploaded_at=datetime.fromisoformat(data['uploaded_at']),
            last_accessed=datetime.fromisoformat(data['last_accessed']) if data.get('last_accessed') else None,
            access_count=data['access_count'],
            is_optimized=data['is_optimized'],
            optimization_level=data['optimization_level']
        )


class CDNService:
    """Enterprise-grade CDN service"""
    
    def __init__(self):
        self.redis_cluster = None
        self.audit_logger = None
        self.cdn_config: Optional[CDNConfig] = None
        self.assets_storage_prefix = "cdn:assets"
        self.cache_storage_prefix = "cdn:cache"
        self.optimization_queue = "cdn:optimization"
        
        # Asset optimization
        self.optimization_workers = 3
        self.optimization_task = None
        self.is_optimizing = False
        
        # Initialize CDN service
        self._initialize_cdn()
    
    def _initialize_cdn(self):
        """Initialize CDN service"""
        try:
            # Load CDN configuration
            self._load_cdn_config()
            
            # Start optimization workers
            if self.cdn_config and self.cdn_config.enabled:
                self.optimization_task = asyncio.create_task(self._optimization_worker())
                self.is_optimizing = True
            
            logger.info("CDN service initialized")
            
        except Exception as e:
            logger.error(f"Failed to initialize CDN service: {str(e)}")
            raise
    
    def _load_cdn_config(self):
        """Load CDN configuration from settings"""
        try:
            provider = getattr(settings, 'CDN_PROVIDER', 'cloudflare')
            enabled = getattr(settings, 'CDN_ENABLED', False)
            
            if not enabled:
                self.cdn_config = CDNConfig(
                    provider=CDNProvider.CUSTOM,
                    enabled=False,
                    base_url="",
                    api_key="",
                    api_secret=""
                )
                return
            
            # Load provider-specific configuration
            if provider == 'cloudflare':
                self.cdn_config = CDNConfig(
                    provider=CDNProvider.CLOUDFLARE,
                    enabled=enabled,
                    base_url=getattr(settings, 'CLOUDFLARE_CDN_URL', ''),
                    api_key=getattr(settings, 'CLOUDFLARE_API_KEY', ''),
                    api_secret=getattr(settings, 'CLOUDFLARE_API_SECRET', ''),
                    zone_id=getattr(settings, 'CLOUDFLARE_ZONE_ID', ''),
                    cache_ttl=getattr(settings, 'CDN_CACHE_TTL', 3600),
                    compression_enabled=getattr(settings, 'CDN_COMPRESSION', True),
                    minification_enabled=getattr(settings, 'CDN_MINIFICATION', True)
                )
            elif provider == 'aws_cloudfront':
                self.cdn_config = CDNConfig(
                    provider=CDNProvider.AWS_CLOUDFRONT,
                    enabled=enabled,
                    base_url=getattr(settings, 'CLOUDFRONT_DOMAIN', ''),
                    api_key=getattr(settings, 'AWS_ACCESS_KEY_ID', ''),
                    api_secret=getattr(settings, 'AWS_SECRET_ACCESS_KEY', ''),
                    cache_ttl=getattr(settings, 'CDN_CACHE_TTL', 3600),
                    compression_enabled=getattr(settings, 'CDN_COMPRESSION', True),
                    minification_enabled=getattr(settings, 'CDN_MINIFICATION', True)
                )
            else:
                # Custom CDN
                self.cdn_config = CDNConfig(
                    provider=CDNProvider.CUSTOM,
                    enabled=enabled,
                    base_url=getattr(settings, 'CDN_BASE_URL', ''),
                    api_key=getattr(settings, 'CDN_API_KEY', ''),
                    api_secret=getattr(settings, 'CDN_API_SECRET', ''),
                    cache_ttl=getattr(settings, 'CDN_CACHE_TTL', 3600),
                    compression_enabled=getattr(settings, 'CDN_COMPRESSION', True),
                    minification_enabled=getattr(settings, 'CDN_MINIFICATION', True)
                )
            
        except Exception as e:
            logger.error(f"Failed to load CDN configuration: {str(e)}")
            raise
    
    async def _get_services(self):
        """Get required services"""
        if not self.redis_cluster:
            self.redis_cluster = await get_redis_cluster()
        
        if not self.audit_logger:
            self.audit_logger = await get_audit_logger()
    
    async def _optimization_worker(self):
        """Asset optimization worker"""
        while self.is_optimizing:
            try:
                await self._get_services()
                
                if not self.redis_cluster:
                    await asyncio.sleep(30)
                    continue
                
                # Get assets for optimization
                assets = await self._get_assets_for_optimization()
                
                for asset in assets:
                    try:
                        await self._optimize_asset(asset)
                    except Exception as e:
                        logger.error(f"Failed to optimize asset {asset.asset_id}: {str(e)}")
                
                await asyncio.sleep(60)  # Check every minute
                
            except Exception as e:
                logger.error(f"Optimization worker error: {str(e)}")
                await asyncio.sleep(30)
    
    async def _get_assets_for_optimization(self) -> List[Asset]:
        """Get assets that need optimization"""
        try:
            if not self.redis_cluster:
                return []
            
            # Get all assets
            assets_data = await self.redis_cluster.hgetall(self.assets_storage_prefix)
            
            assets = []
            for asset_data in assets_data.values():
                try:
                    asset_dict = json.loads(asset_data)
                    asset = Asset.from_dict(asset_dict)
                    
                    # Check if asset needs optimization
                    if not asset.is_optimized and asset.asset_type in [AssetType.IMAGE, AssetType.CSS, AssetType.JAVASCRIPT]:
                        assets.append(asset)
                        
                except Exception as e:
                    logger.error(f"Failed to parse asset: {str(e)}")
                    continue
            
            return assets
            
        except Exception as e:
            logger.error(f"Failed to get assets for optimization: {str(e)}")
            return []
    
    async def _optimize_asset(self, asset: Asset):
        """Optimize an asset"""
        try:
            # This is a simplified optimization
            # In a real implementation, you'd use libraries like Pillow for images, cssmin for CSS, etc.
            
            if asset.asset_type == AssetType.IMAGE:
                await self._optimize_image(asset)
            elif asset.asset_type == AssetType.CSS:
                await self._optimize_css(asset)
            elif asset.asset_type == AssetType.JAVASCRIPT:
                await self._optimize_javascript(asset)
            
            # Update asset
            asset.is_optimized = True
            asset.optimization_level = 1
            await self._store_asset(asset)
            
            logger.info(f"Optimized asset {asset.asset_id}")
            
        except Exception as e:
            logger.error(f"Failed to optimize asset {asset.asset_id}: {str(e)}")
    
    async def _optimize_image(self, asset: Asset):
        """Optimize image asset"""
        # Placeholder for image optimization
        # In a real implementation, you'd use Pillow or similar
        pass
    
    async def _optimize_css(self, asset: Asset):
        """Optimize CSS asset"""
        # Placeholder for CSS optimization
        # In a real implementation, you'd use cssmin or similar
        pass
    
    async def _optimize_javascript(self, asset: Asset):
        """Optimize JavaScript asset"""
        # Placeholder for JavaScript optimization
        # In a real implementation, you'd use uglify-js or similar
        pass
    
    async def upload_asset(
        self,
        file_path: str,
        filename: str = None,
        asset_type: AssetType = None,
        optimize: bool = True
    ) -> Asset:
        """Upload an asset to CDN"""
        try:
            await self._get_services()
            
            if not self.cdn_config or not self.cdn_config.enabled:
                raise Exception("CDN is not enabled")
            
            # Read file
            async with aiofiles.open(file_path, 'rb') as f:
                file_data = await f.read()
            
            # Generate asset ID and hash
            asset_id = str(uuid.uuid4())
            file_hash = hashlib.sha256(file_data).hexdigest()
            
            # Determine filename and asset type
            if not filename:
                filename = os.path.basename(file_path)
            
            if not asset_type:
                asset_type = self._detect_asset_type(filename)
            
            # Generate CDN URL
            cdn_url = f"{self.cdn_config.base_url.rstrip('/')}/{asset_id}/{filename}"
            
            # Upload to CDN
            await self._upload_to_cdn(file_data, cdn_url, filename)
            
            # Create asset record
            asset = Asset(
                asset_id=asset_id,
                filename=filename,
                original_path=file_path,
                cdn_url=cdn_url,
                asset_type=asset_type,
                size=len(file_data),
                mime_type=mimetypes.guess_type(filename)[0] or 'application/octet-stream',
                hash=file_hash,
                uploaded_at=datetime.utcnow(),
                is_optimized=not optimize
            )
            
            # Store asset
            await self._store_asset(asset)
            
            # Add to optimization queue if needed
            if optimize and asset_type in [AssetType.IMAGE, AssetType.CSS, AssetType.JAVASCRIPT]:
                await self._add_to_optimization_queue(asset)
            
            # Log audit event
            await self.audit_logger.log_data_access(
                action="upload",
                resource=f"cdn_asset:{asset_id}",
                details={
                    'filename': filename,
                    'asset_type': asset_type.value,
                    'size': len(file_data),
                    'cdn_url': cdn_url
                }
            )
            
            logger.info(f"Uploaded asset {asset_id} to CDN")
            return asset
            
        except Exception as e:
            logger.error(f"Failed to upload asset: {str(e)}")
            raise
    
    async def _upload_to_cdn(self, file_data: bytes, cdn_url: str, filename: str):
        """Upload file data to CDN"""
        try:
            if self.cdn_config.provider == CDNProvider.CLOUDFLARE:
                await self._upload_to_cloudflare(file_data, cdn_url, filename)
            elif self.cdn_config.provider == CDNProvider.AWS_CLOUDFRONT:
                await self._upload_to_cloudfront(file_data, cdn_url, filename)
            else:
                await self._upload_to_custom_cdn(file_data, cdn_url, filename)
                
        except Exception as e:
            logger.error(f"Failed to upload to CDN: {str(e)}")
            raise
    
    async def _upload_to_cloudflare(self, file_data: bytes, cdn_url: str, filename: str):
        """Upload to Cloudflare CDN"""
        try:
            # This is a simplified implementation
            # In a real implementation, you'd use the Cloudflare API
            
            headers = {
                'Authorization': f'Bearer {self.cdn_config.api_key}',
                'Content-Type': 'application/octet-stream'
            }
            
            # Extract path from CDN URL
            path = cdn_url.replace(self.cdn_config.base_url, '')
            
            # Upload file (simplified - would need actual Cloudflare API calls)
            logger.info(f"Uploading to Cloudflare: {path}")
            
        except Exception as e:
            logger.error(f"Failed to upload to Cloudflare: {str(e)}")
            raise
    
    async def _upload_to_cloudfront(self, file_data: bytes, cdn_url: str, filename: str):
        """Upload to AWS CloudFront CDN"""
        try:
            # This is a simplified implementation
            # In a real implementation, you'd use boto3 for S3 + CloudFront
            
            logger.info(f"Uploading to CloudFront: {cdn_url}")
            
        except Exception as e:
            logger.error(f"Failed to upload to CloudFront: {str(e)}")
            raise
    
    async def _upload_to_custom_cdn(self, file_data: bytes, cdn_url: str, filename: str):
        """Upload to custom CDN"""
        try:
            # This is a simplified implementation
            # In a real implementation, you'd use the custom CDN API
            
            logger.info(f"Uploading to custom CDN: {cdn_url}")
            
        except Exception as e:
            logger.error(f"Failed to upload to custom CDN: {str(e)}")
            raise
    
    def _detect_asset_type(self, filename: str) -> AssetType:
        """Detect asset type from filename"""
        ext = os.path.splitext(filename)[1].lower()
        
        image_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg', '.ico'}
        css_extensions = {'.css'}
        js_extensions = {'.js'}
        font_extensions = {'.woff', '.woff2', '.ttf', '.otf', '.eot'}
        video_extensions = {'.mp4', '.webm', '.ogg', '.avi', '.mov'}
        audio_extensions = {'.mp3', '.wav', '.ogg', '.aac'}
        doc_extensions = {'.pdf', '.doc', '.docx', '.txt', '.rtf'}
        
        if ext in image_extensions:
            return AssetType.IMAGE
        elif ext in css_extensions:
            return AssetType.CSS
        elif ext in js_extensions:
            return AssetType.JAVASCRIPT
        elif ext in font_extensions:
            return AssetType.FONT
        elif ext in video_extensions:
            return AssetType.VIDEO
        elif ext in audio_extensions:
            return AssetType.AUDIO
        elif ext in doc_extensions:
            return AssetType.DOCUMENT
        else:
            return AssetType.OTHER
    
    async def _store_asset(self, asset: Asset):
        """Store asset in Redis"""
        try:
            if not self.redis_cluster:
                return
            
            await self.redis_cluster.hset(
                self.assets_storage_prefix,
                asset.asset_id,
                json.dumps(asset.to_dict())
            )
            
        except Exception as e:
            logger.error(f"Failed to store asset: {str(e)}")
    
    async def _add_to_optimization_queue(self, asset: Asset):
        """Add asset to optimization queue"""
        try:
            if not self.redis_cluster:
                return
            
            await self.redis_cluster.lpush(
                self.optimization_queue,
                asset.asset_id
            )
            
        except Exception as e:
            logger.error(f"Failed to add asset to optimization queue: {str(e)}")
    
    async def get_asset(self, asset_id: str) -> Optional[Asset]:
        """Get asset by ID"""
        try:
            await self._get_services()
            
            if not self.redis_cluster:
                return None
            
            asset_data = await self.redis_cluster.hget(self.assets_storage_prefix, asset_id)
            if not asset_data:
                return None
            
            asset_dict = json.loads(asset_data)
            asset = Asset.from_dict(asset_dict)
            
            # Update access count and last accessed
            asset.access_count += 1
            asset.last_accessed = datetime.utcnow()
            await self._store_asset(asset)
            
            return asset
            
        except Exception as e:
            logger.error(f"Failed to get asset {asset_id}: {str(e)}")
            return None
    
    async def get_asset_by_filename(self, filename: str) -> Optional[Asset]:
        """Get asset by filename"""
        try:
            await self._get_services()
            
            if not self.redis_cluster:
                return None
            
            # Get all assets
            assets_data = await self.redis_cluster.hgetall(self.assets_storage_prefix)
            
            for asset_data in assets_data.values():
                try:
                    asset_dict = json.loads(asset_data)
                    if asset_dict['filename'] == filename:
                        asset = Asset.from_dict(asset_dict)
                        
                        # Update access count and last accessed
                        asset.access_count += 1
                        asset.last_accessed = datetime.utcnow()
                        await self._store_asset(asset)
                        
                        return asset
                        
                except Exception as e:
                    logger.error(f"Failed to parse asset: {str(e)}")
                    continue
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to get asset by filename {filename}: {str(e)}")
            return None
    
    async def delete_asset(self, asset_id: str) -> bool:
        """Delete an asset"""
        try:
            await self._get_services()
            
            if not self.redis_cluster:
                return False
            
            # Get asset
            asset = await self.get_asset(asset_id)
            if not asset:
                return False
            
            # Delete from CDN
            await self._delete_from_cdn(asset.cdn_url)
            
            # Delete from Redis
            await self.redis_cluster.hdel(self.assets_storage_prefix, asset_id)
            
            # Log audit event
            await self.audit_logger.log_data_access(
                action="delete",
                resource=f"cdn_asset:{asset_id}",
                details={
                    'filename': asset.filename,
                    'asset_type': asset.asset_type.value,
                    'cdn_url': asset.cdn_url
                }
            )
            
            logger.info(f"Deleted asset {asset_id}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete asset {asset_id}: {str(e)}")
            return False
    
    async def _delete_from_cdn(self, cdn_url: str):
        """Delete asset from CDN"""
        try:
            if self.cdn_config.provider == CDNProvider.CLOUDFLARE:
                await self._delete_from_cloudflare(cdn_url)
            elif self.cdn_config.provider == CDNProvider.AWS_CLOUDFRONT:
                await self._delete_from_cloudfront(cdn_url)
            else:
                await self._delete_from_custom_cdn(cdn_url)
                
        except Exception as e:
            logger.error(f"Failed to delete from CDN: {str(e)}")
    
    async def _delete_from_cloudflare(self, cdn_url: str):
        """Delete from Cloudflare CDN"""
        # Simplified implementation
        logger.info(f"Deleting from Cloudflare: {cdn_url}")
    
    async def _delete_from_cloudfront(self, cdn_url: str):
        """Delete from AWS CloudFront CDN"""
        # Simplified implementation
        logger.info(f"Deleting from CloudFront: {cdn_url}")
    
    async def _delete_from_custom_cdn(self, cdn_url: str):
        """Delete from custom CDN"""
        # Simplified implementation
        logger.info(f"Deleting from custom CDN: {cdn_url}")
    
    async def purge_cache(self, asset_id: str = None) -> bool:
        """Purge CDN cache"""
        try:
            await self._get_services()
            
            if not self.cdn_config or not self.cdn_config.enabled:
                return False
            
            if asset_id:
                # Purge specific asset
                asset = await self.get_asset(asset_id)
                if asset:
                    await self._purge_asset_cache(asset.cdn_url)
            else:
                # Purge all cache
                await self._purge_all_cache()
            
            logger.info(f"Purged CDN cache for asset {asset_id or 'all'}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to purge cache: {str(e)}")
            return False
    
    async def _purge_asset_cache(self, cdn_url: str):
        """Purge specific asset cache"""
        try:
            if self.cdn_config.provider == CDNProvider.CLOUDFLARE:
                await self._purge_cloudflare_cache(cdn_url)
            elif self.cdn_config.provider == CDNProvider.AWS_CLOUDFRONT:
                await self._purge_cloudfront_cache(cdn_url)
            else:
                await self._purge_custom_cdn_cache(cdn_url)
                
        except Exception as e:
            logger.error(f"Failed to purge asset cache: {str(e)}")
    
    async def _purge_all_cache(self):
        """Purge all cache"""
        try:
            if self.cdn_config.provider == CDNProvider.CLOUDFLARE:
                await self._purge_cloudflare_all_cache()
            elif self.cdn_config.provider == CDNProvider.AWS_CLOUDFRONT:
                await self._purge_cloudfront_all_cache()
            else:
                await self._purge_custom_cdn_all_cache()
                
        except Exception as e:
            logger.error(f"Failed to purge all cache: {str(e)}")
    
    async def _purge_cloudflare_cache(self, cdn_url: str):
        """Purge Cloudflare cache"""
        # Simplified implementation
        logger.info(f"Purging Cloudflare cache: {cdn_url}")
    
    async def _purge_cloudflare_all_cache(self):
        """Purge all Cloudflare cache"""
        # Simplified implementation
        logger.info("Purging all Cloudflare cache")
    
    async def _purge_cloudfront_cache(self, cdn_url: str):
        """Purge CloudFront cache"""
        # Simplified implementation
        logger.info(f"Purging CloudFront cache: {cdn_url}")
    
    async def _purge_cloudfront_all_cache(self):
        """Purge all CloudFront cache"""
        # Simplified implementation
        logger.info("Purging all CloudFront cache")
    
    async def _purge_custom_cdn_cache(self, cdn_url: str):
        """Purge custom CDN cache"""
        # Simplified implementation
        logger.info(f"Purging custom CDN cache: {cdn_url}")
    
    async def _purge_custom_cdn_all_cache(self):
        """Purge all custom CDN cache"""
        # Simplified implementation
        logger.info("Purging all custom CDN cache")
    
    async def get_cdn_stats(self) -> Dict[str, Any]:
        """Get CDN statistics"""
        try:
            await self._get_services()
            
            if not self.redis_cluster:
                return {}
            
            # Get all assets
            assets_data = await self.redis_cluster.hgetall(self.assets_storage_prefix)
            
            stats = {
                'total_assets': len(assets_data),
                'assets_by_type': {},
                'total_size': 0,
                'optimized_assets': 0,
                'total_access_count': 0,
                'most_accessed_assets': [],
                'cdn_config': {
                    'provider': self.cdn_config.provider.value if self.cdn_config else 'none',
                    'enabled': self.cdn_config.enabled if self.cdn_config else False,
                    'base_url': self.cdn_config.base_url if self.cdn_config else ''
                }
            }
            
            assets = []
            for asset_data in assets_data.values():
                try:
                    asset_dict = json.loads(asset_data)
                    asset = Asset.from_dict(asset_dict)
                    assets.append(asset)
                    
                    # Count by type
                    asset_type = asset.asset_type.value
                    stats['assets_by_type'][asset_type] = stats['assets_by_type'].get(asset_type, 0) + 1
                    
                    # Sum total size
                    stats['total_size'] += asset.size
                    
                    # Count optimized assets
                    if asset.is_optimized:
                        stats['optimized_assets'] += 1
                    
                    # Sum access count
                    stats['total_access_count'] += asset.access_count
                    
                except Exception as e:
                    logger.error(f"Failed to parse asset for stats: {str(e)}")
                    continue
            
            # Get most accessed assets
            most_accessed = sorted(assets, key=lambda a: a.access_count, reverse=True)[:10]
            stats['most_accessed_assets'] = [
                {
                    'asset_id': asset.asset_id,
                    'filename': asset.filename,
                    'access_count': asset.access_count,
                    'asset_type': asset.asset_type.value
                }
                for asset in most_accessed
            ]
            
            return stats
            
        except Exception as e:
            logger.error(f"Failed to get CDN stats: {str(e)}")
            return {}
    
    async def shutdown(self):
        """Shutdown CDN service"""
        try:
            self.is_optimizing = False
            
            if self.optimization_task:
                self.optimization_task.cancel()
                try:
                    await self.optimization_task
                except asyncio.CancelledError:
                    pass
            
            logger.info("CDN service shutdown complete")
            
        except Exception as e:
            logger.error(f"CDN service shutdown error: {str(e)}")


# Global CDN service instance (lazy initialization)
cdn_service = None

def get_cdn_service_instance():
    """Get or create CDN service instance"""
    global cdn_service
    if cdn_service is None:
        cdn_service = CDNService()
    return cdn_service


async def get_cdn_service() -> CDNService:
    """Get CDN service instance"""
    return get_cdn_service_instance()
